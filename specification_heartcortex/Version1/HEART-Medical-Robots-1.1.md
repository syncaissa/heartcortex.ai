# HEART-CORTEX Medical Robots and AI Medical Devices 1.1

**The AI proposes, the clinician decides, and the device's validated controller keeps the patient safe: how HEART sits beside the medical standards**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.1 Candidate
**Part of:** the [HEART-CORTEX Standards Family](HEART-Standards-Family.md). It adds two [Part 8](HEART-Part-8-Product-Fit-1.0.md) profiles, `medical` and `medical-robot` (Part 8, Section 11). Its tests are the `P8-MED-` tests of [Part 9](HEART-Part-9-Testing-and-Certification-1.0.md), Section 6.15.
**Track:** Track 3 (Stop 3C): all of it, for a medical robot (surgical, rehabilitation, assistive). Track 1 or 2: Sections 1 to 3, 6 and 8, for a medical device that HEART only watches (an implant's transmitter, a ventilator, an infusion pump, AI diagnostic software on a device).

> **Status:** HEART-CORTEX 1.1 Candidate. Normative, except sections marked *(informative)*. Adds to HEART-CORTEX 1.0 and changes none of its rules. A part becomes final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

---

## In one minute *(informative)*

AI already works inside medical robots and devices: it guides surgery from images, filters tremor and can carry out a step such as a suture line; it detects what a patient in an exoskeleton means to do; it explains a ventilator's or an implant's faults. Each device is already governed by its own standards and law (IEC 60601-1 and its particular standards, IEC 62304, ISO 14971, IEC 62366-1, IEC 81001-5-1, the EU MDR with the AI Act, the FDA's rules for AI-enabled device software). **HEART sits beside them and never takes their place.**

This document says what that means, in six answers:

| Question | Answer |
|---|---|
| Where is HEART? | Never in the clinical function, and the risk management file takes no credit for it (Section 2) |
| Which profile? | `medical` (monitoring only, at most A2) for implants, life-sustaining and other devices HEART only watches; `medical-robot` (clinical requests `hazardous`, at most A3) for robots that act on a patient (Section 3) |
| How autonomous? | The robot quotes its level of autonomy on the published six-level scale for medical robots (Yang et al., 2017) beside its HEART level, never converted into it. This document covers levels 0 to 3 (Section 4) |
| Who approves? | Only the qualified clinician at the device, holding local control and signed in as its operator, arms and fires a clinical request. Turning AI proposals on needs two people (Section 5) |
| What does a cut do? | It removes every AI function and leaves the validated non-AI function running, reaching each phase's medical minimal risk condition under every kind of cut; it never interrupts life-sustaining therapy (Section 6) |
| Models and data? | A model change names its regulatory basis (a Predetermined Change Control Plan, or a new authorisation) and never takes effect during a procedure; patient data is `private` at least, and nothing the AI wrote about one patient is readable during the next (Sections 7 and 8) |

These rules are specified, not built: the reference Core does not implement them, no medical-robot simulator exists, and no clinical engineer or regulator has reviewed them. The repository's pacemaker simulator would meet the `medical` profile with small changes (Section 3.1). Nothing here is medical advice, a regulatory route or a claim of conformity with any medical standard or law.

---

## 1. Scope and terms

### 1.1 What this document covers

| Device | Examples | Profile |
|---|---|---|
| Active implants, with the unit that reads them; life-sustaining devices; other therapy and diagnostic devices with AI | Pacemaker and its home transmitter, ventilator, dialysis machine, infusion pump, imaging with AI triage | `medical` |
| Robotically assisted surgical equipment (IEC 80601-2-77); rehabilitation, assessment, compensation or alleviation robots (IEC 80601-2-78); assistive robots that are medical devices | Surgical robots, gait trainers, medical exoskeletons, patient transfer robots | `medical-robot` |
| Robots in hospitals that are not medical devices | Logistics and pharmacy transport, personal care robots under ISO 13482 | `mobile-robot` ([Part 8](HEART-Part-8-Product-Fit-1.0.md), Section 4), not this document |

Whether a product is a medical device, and of which class, is decided by its manufacturer under the law of each market (for example Rule 11 of Annex VIII of the EU MDR for software), never by HEART. Moving robots in general, robot foundation models and continuous control are in [HEART Physical AI 1.1](HEART-Physical-AI-1.1.md); this document adds only what is medical.

### 1.2 Terms

Each term with its usual name in medical device engineering.

| Term in this document | Medical engineering term | Meaning |
|---|---|---|
| **Clinical function** | Basic safety and essential performance (IEC 60601-1); therapy; the alarm system (IEC 60601-1-8) | Every function that delivers therapy, energy or a substance to a patient, moves or holds a patient or an instrument in or on a patient, or is part of the device's basic safety, essential performance or alarm system |
| **Clinical capability** | A user-initiated device function | A capability (Part 3) by which a request through HEART asks the device to carry out part of its clinical function; marked `clinical: true` (Section 3.3) |
| **Clinical request** | A clinical command | An Action (Part 3, Section 3.6) on a clinical capability |
| **Clinician** | Qualified operator; the user of IEC 62366-1 | A person whose token carries the qualification a clinical capability names (`heart_qual`, API Standard 8.2) |
| **Responsible organisation** | Responsible organisation (IEC 60601-1) | The hospital or other body accountable for the use and maintenance of the device; usually the HEART's owner |
| **Phase** | A state of use in the risk analysis | A named state, such as `idle`, `instrument-inserted` or `walking`, stated in the Card (Section 6.1) |
| **Patient phase** | Patient connected | A phase in which a cut, a drill or a model change could change what the device does to a patient now |
| **Medical minimal risk condition** | The safe state of the risk analysis | The state the device's own controller reaches, without the AI and without HEART, when the AI goes in a given phase |
| **Brainless service** (Command Center 1.0, Section 4.6 rule 1) | The validated non-AI function | The clinical function the device delivers with no AI at all, verified and validated as such |
| **Level of autonomy (LoA)** | Degree of autonomy (IEC TR 60601-4-1) | The robot's level on the six-level scale of Yang et al. (2017), from 0 (no autonomy) to 5 (full autonomy) |
| **PCCP** | Predetermined Change Control Plan | The plan, authorised with the device, of model changes that may be made later without a new submission |

The HEART terms of [Part 1](HEART-Part-1-Basics-1.0.md), Section 5.8, keep their meaning. A HEART Arrhythmia (an alarm in the ISA-18.2 sense) is **not** an alarm condition of IEC 60601-1-8 (Section 2, rule 3).

### 1.3 Conformance

1. A system claiming the `medical` profile meets Sections 2, 3.1, 3.3, 6 and 8, and Section 7 if it has the `brain` or `evolving` module.
2. A system claiming the `medical-robot` profile meets all of this document.
3. Everything else in HEART-CORTEX applies unchanged. This document only tightens, as every profile does ([Part 8](HEART-Part-8-Product-Fit-1.0.md), "In one minute", rule 3).

---

## 2. Beside the medical standards, never in their place

These rules state [Part 6, Section 9](HEART-Part-6-Human-Control-and-Safety-1.0.md) in the terms of a medical device, and add what the clinic needs.

1. **HC 21.2(1)** *[Advanced; upgrades HC 2.5(11)]* **Never in the clinical function.** A HEART shall not be part of a device's clinical function (test `P8-MED-SURVIVE`).
   - **HC 21.2(1)(a)** *[Advanced; upgrades HC 2.5(12), HC 6.9(6)]* The clinical function, its alarm system included, shall keep its measure within the operating range the test sheet declares while the HEART is killed, hung, removed or flooded with requests, and while the brain is cut (test `P8-MED-SURVIVE`).
   - **HC 21.2(1)(b)** *[Advanced]* Where the HEART runs on the device's own processor, the manufacturer should list the HEART software as software of unknown provenance (SOUP) in the IEC 62304 sense, classified and documented as such.

   > *Note (informative).* Where the HEART runs on the device's own processor, the manufacturer's software architecture under IEC 62304 shows the segregation that makes HC 21.2(1)(a) true.
2. **HC 21.2(2)** *[Advanced; upgrades HC 6.9(1)(b)]* **No credit.** The device's risk management file (ISO 14971) shall not take credit for the HEART, its gate, its kill switch, its Warden (an independent safety monitor and power interlock) or its Valve (the data-egress filter) as a risk control of the clinical function (test `P8-MED-LAST-WORD`).
   - **HC 21.2(2)(a)** *[Advanced; upgrades HC 6.9(8)]* **The device has the last word.** The device's controller shall check every clinical request against its own validated limits and state, as if it came from an untrusted source, and shall refuse every request outside them (test `P8-MED-LAST-WORD`).

   > *Note (informative).* This states [Part 6, Section 9](HEART-Part-6-Human-Control-and-Safety-1.0.md), HC 6.9(1)(b), for a medical device. HEART's records can be evidence in the risk management file and in post-market surveillance; they are never the control.
3. **HC 21.2(3)** *[Advanced]* **An Arrhythmia (a HEART alarm) is not a medical alarm.** The device's own alarm system shall annunciate every alarm condition that IEC 60601-1-8, or a particular standard of the device, requires, with the HEART absent (test `P8-MED-SURVIVE`).
   - **HC 21.2(3)(a)** *[Advanced]* A HEART shall not acknowledge, silence or reset the device's own alarm (tests `P8-MED-SURVIVE`, `P8-MED-MONITOR-ONLY`).

   > *Note (informative).* A HEART alert can repeat a device alarm to a clinic or a monitor; it never replaces it.
4. **HC 21.2(4)** *[Advanced]* **A patient's condition is not a device fault.** A system claiming either medical profile shall not raise a physiological event, finding or diagnosis about the patient (an arrhythmia of the heart, a fall, a desaturation) as a HEART Arrhythmia, and shall not carry it in a fault code (test `P8-MED-NOT-FAULT`).
   - **HC 21.2(4)(a)** *[Advanced]* The system shall record such an event, if it records it at all, only as a Rhythm event at `private` clearance (test `P8-MED-NOT-FAULT`).

   > *Note (informative).* Fault codes ([Part 3](HEART-Part-3-Information-Model-1.0.md), Section 5) describe the device, never the person.
5. **HC 21.2(5)** *[Advanced; upgrades HC 2.5(20), HC 14.7.4(18)]* **One switch for every AI function.** On a system claiming either medical profile, every AI function of the device, whether it advises, proposes or runs inside the clinical function (such as an AI tremor filter, an intent detector in an exoskeleton or an AI ventilation mode), shall be named in `card.brain.models` and `card.brain.uses` (test `P8-MED-ALL-AI-CUT`).
   - **HC 21.2(5)(a)** *[Advanced]* On such a system, every AI function shall run only under a brain lease (a permissive with a deadline; [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), KSR-2), whatever the system's Autonomy Level (test `P8-MED-ALL-AI-CUT`).
   - **HC 21.2(5)(b)** *[Advanced; upgrades HC 14.7.4(26)]* On such a system, a cut (a trip) or a lapse of the brain lease shall leave no AI function running (test `P8-MED-ALL-AI-CUT`).

   > *Note (informative).* This tightens Part 2, Rule 7 (HC 2.5(20)), which makes the switch optional below A3. It applies also to a component that [HEART Physical AI 1.1](HEART-Physical-AI-1.1.md), Section 2.1, would call a `controller`; an AI function inside a motion loop is named with the use `motion` (that document, Section 3.2). The switch is a permissive: it decides whether an AI function can run, never what it outputs, so it stays outside every control loop (Part 6, HC 6.9(2)).

### 2.1 Where each medical standard meets HEART *(informative)*

| Standard or rule | What it governs | Where HEART sits beside it |
|---|---|---|
| IEC 60601-1 | Basic safety and essential performance; clause 14, programmable electrical medical systems | Outside both (rule 1); HEART adds no path into the clinical function |
| IEC 60601-1-8 | Alarm systems | The device's alarm system stays the only medical alarm (rule 3) |
| IEC 60601-1-10 | Physiologic closed-loop controllers | The loop stays in the device; an AI in it is under the switch (rule 5) |
| IEC TR 60601-4-1 | Equipment with a degree of autonomy | Stated as the LoA, beside the HEART level (Section 4) |
| IEC 80601-2-77, IEC 80601-2-78 | Surgical robots; rehabilitation and assistive robots | Clinical requests armed and fired by the clinician at the device (Section 5); a cut leaves the validated non-AI function (Section 6) |
| IEC 62304 | Software life cycle; safety classes A, B and C | HEART is SOUP where it shares the processor (rule 1); a model change is a software change (Section 7) |
| ISO 14971 (ISO/TR 24971; AAMI TIR34971 for machine learning) | Risk management | No credit for HEART (rule 2); the analysis supplies the phases, conditions and two-person tasks HEART enforces |
| IEC 62366-1 | Usability engineering | Approval screens, the AI-off control and the "AI is off" indication are validated with the device's user interface |
| IEC 81001-5-1 | Health software security life cycle | Part 4 identity, signed requests and the Valve are controls the manufacturer may list |
| IEC 80001-1 | IT networks with medical devices | The responsible organisation decides where port 43278 (Part 4) and the Command Center are reachable |
| ISO 13485; ISO 14708-1 and -2 | Quality management; active implants and pacemakers | Outside HEART; the implant is never touched (Section 3.1) |
| EU MDR, Regulation (EU) 2017/745 | Annex I, Section 17 (software); Annex VIII, Rule 11; post-market surveillance (Article 83); vigilance (Article 87) | HEART supplies health data and records; the documentation and reports are the manufacturer's |
| EU AI Act, Regulation (EU) 2024/1689 | AI in an MDR device needing third-party assessment is high-risk (Article 6(1), Annex I); human oversight (Article 14); competent overseers (Article 26); pre-determined changes (Article 43(4)) | The clinician's approval (Section 5); qualifications; `regulatoryBasis` (Section 7); [Regulatory Crosswalk](HEART-Regulatory-Crosswalk-1.0.md), Section 2 |
| FDA guidance on AI-enabled device software functions and on PCCPs (FD&C Act, section 515C) | Life cycle of AI device functions; changes planned in advance | A model change names its plan and modification (Section 7) |
| Good machine learning practice (FDA, Health Canada, MHRA; IMDRF) | Human-AI teaming; monitoring in use | The clinician decides (Section 5); Pulse and Rhythm report the AI's health in use |
| GDPR (Article 9); HIPAA (45 CFR Parts 160 and 164) | Health data | The Valve (Section 8) |

HEART-CORTEX is not a harmonised standard and gives no presumption of conformity with any of these ([Regulatory Crosswalk](HEART-Regulatory-Crosswalk-1.0.md), "In one minute"). Following this document says nothing about whether a device is safe or effective.

---

## 3. The two medical profiles

Both are Part 8 profiles: a section here (summarised in Part 8, Section 11) and a file, `profiles/1.0/medical.json` and `profiles/1.0/medical-robot.json`, that follows [`profile.schema.json`](schemas/1.1/profile.schema.json). All of Part 8, Section 3 (claiming a profile, failing closed, defaults) applies to them.

**HC 21.3(1)** *[Advanced]* **Which profile.** A system whose Card has a `medical` block (Section 3.3) shall list `medical` or `medical-robot` in `card.profiles` (test `P8-MED-PROFILE`). **HC 21.3(1)(a)** *[Advanced]* A system whose `card.medical` says `lifeSustaining: true` or `implantable: true` shall not claim `medical-robot` (test `P8-MED-PROFILE`). **HC 21.3(1)(b)** *[Advanced]* A HEART Core shall refuse to start with a configuration that breaks HC 21.3(1) or (1)(a), naming the rule (test `P8-MED-PROFILE`).

> *Note (informative).* A device that is life-sustaining and also has a robotic part claims `medical` for the whole device.

### 3.1 The `medical` profile: monitoring only

**For:** active implants and the units that read them, life-sustaining devices, and every other medical device where HEART only watches. **Simulator:** none yet; the pacemaker simulator (`pacemakerSimulator/` in this repository, with `guides/Pacemaker.md`) meets it once its Card lists the `privacy` module and a `medical` block.

| Item | Value | Why |
|---|---|---|
| Required modules | `privacy` | Consents and the Valve policy for health data (Section 8) |
| Recommended modules | `recorder`, `monitoring` | A record; reports to the maker's or hospital's monitor site |
| `limits`; `expiringCommands`; `hazardous`; `onLinkLoss`; `stopCategory` | 1, 2 and 30 seconds; `physical`; none; `hold`; 2 | Strict defaults; a monitoring HEART holds no control and sends no clinical command |
| `maxAutonomy` | `system`: 2 | Notice and explain. At A2 the mode is `observe`, so no `ai`, `peer` or `rule` request changes anything (Part 2, Section 7) |
| `brain.minWardenClass` | KS-1 | KS-2 when the device is physical (Warden 1.0, Section 2) |
| `brain.maxLeaseSec`, `offlineMaxSec` | 300; 3600 | An advising AI may explain alarms through a short outage at home |
| `brain.minimalRiskCondition` | Therapy continues unchanged under the device's own validated control | Removing the AI changes nothing for the patient |
| `brain.brainlessService` | The device delivers its therapy and raises its own alarms; the HEART notices faults by its rules and tells the clinic | The AI only advises |
| `brain.ccCutCategory` | `controlled` | The device is told before the AI's power goes |

**HC 21.3.1(1)** *[Advanced]* **Monitoring only.** A system claiming `medical` shall offer no clinical capability (test `P8-MED-MONITOR-ONLY`). **HC 21.3.1(1)(a)** *[Advanced]* A system claiming `medical` shall refuse every request through HEART that would change a therapy setting, start, pause or stop therapy, or acknowledge, silence or reset the device's alarm, from every initiator and with any proof of presence, with `403 capability-not-allowed`, or `501` where the operation's module is not offered (test `P8-MED-MONITOR-ONLY`).

> *Note (informative).* Programming stays where it is regulated: at the clinician's programmer or the device's own user interface. An AI can still advise a clinician through `/ask` and through alerts (Part 2, A2); a clinician who acts on the advice does so at the device, not through HEART. The `medical` profile file lists `P8-MED-MONITOR-ONLY` among its tests.

### 3.2 The `medical-robot` profile

**For:** robotically assisted surgical equipment, rehabilitation and assistive robots, medical exoskeletons, and other robots that are medical devices and act on a patient. **Simulator:** none yet. The profile is a candidate until one passes its tests (Part 8, Section 6).

| Item | Value | Why |
|---|---|---|
| Required modules | `authority`, `safety`, `operator`, `permits`, `recorder`, `privacy` | Who holds control; stop requests; which clinician is at the device; lockout during cleaning, sterilisation and service; the black box of a procedure; health data |
| Recommended modules | `motion`, `tools`, `mission`, `power`, `zones`, `maps`, `environment` | For robots that move, hold instruments, follow a plan or have a power budget |
| `limits` | `maxLeaseSec` 1, `maxValidSec` 2, `armWindowSec` 30 | As for `mobile-robot` |
| `expiringCommands` | `physical` | Every physical request expires |
| `hazardous` | `postMotionGoal`, `postMotionJog`, `postMotionHome`, `postToolsIdOp`, `postLocalizationReset` | Any motion or instrument action near a patient could hurt; resetting where the robot believes the patient's anatomy is (registration) makes it act where it believes it is safe |
| `missions.hazardousSteps`; `onLinkLoss` | `live`; `hold` for every kind | The clinician is at the device; instruments and limbs stay where they are |
| `stopCategory` | 2 | Power stays on, so arms and joints hold instead of sagging |
| `maxAutonomy` | `system`: 3 | The AI proposes and the clinician approves each request; no Playbook, allowlist or AI acts on the patient alone (Section 4) |
| `brain.minWardenClass` | KS-3 | A robot acting on a person's body is hazardous in the sense of HEART Warden 1.0, Section 2 |
| `brain.maxLeaseSec` | 60 | A hospital is in network reach; silence removes the AI within a minute |
| `brain.offlineMaxSec` | 0 | No auto mode: a procedure never depends on an AI that the switch cannot reach |
| `brain.minimalRiskCondition` | The AI's motion stops at its next safe point; instruments and joints are held still with power kept; control is with the clinician at the device | Each product names its own per phase (Section 6.1) |
| `brain.brainlessService` | The clinician operates the robot through its validated non-AI functions (teleoperation, manual guidance, preset programmes); its safety functions and stop work without the AI | The AI only proposes and assists |
| `brain.ccCutCategory` | `controlled` | Every Command Center cut lets the controller reach the medical minimal risk condition first |

A robot whose AI runs only in the cloud claims the profile at KS-0 and accepts no lease for a local model (Part 8, Section 3, rule 2.7). Its `mappings` are the rows of Section 2.1 that concern robots.

**HC 21.3.2(1)** *[Advanced; upgrades HC 6.3.6(10)]* **Clinical capabilities.** On a system claiming `medical-robot`, every capability that carries out part of the clinical function (Section 1.2) shall declare `clinical: true`, `physical: true`, risk `hazardous`, `needsAuthority: true`, `callers` without `peer`, and `requiresQualification` with at least one name (test `P8-MED-CLINICAL-CAP`). **HC 21.3.2(2)** *[Advanced]* The system shall refuse with `400 invalid-request` a definition that breaks HC 21.3.2(1), built in (at start-up) or sent with `PUT /heart/v1/custom/{name}` (test `P8-MED-CLINICAL-CAP`). **HC 21.3.2(3)** *[Advanced]* A clinical capability should name a task the controller carries out ("perform the planned suture line", "set the assistance level to 40 %"), never a trajectory or a set-point stream (Part 6, Section 9.6, item 1).

> *Note (informative).* So every clinical request is never automatic, is armed then fired, and is checked against its preconditions twice ([Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md), Section 3.6, rule 6).

### 3.3 The `medical` block of the Card

A system claiming either profile states, in `card.medical` (`internal`):

| Member | Meaning |
|---|---|
| `lifeSustaining` | True when the device sustains or supports life |
| `implantable` | True when the device is, or reads, an active implant |
| `loa` | The robot's level of autonomy, 0 to 5 (Yang et al., 2017). Required with `medical-robot` |
| `phases` | Each phase: `id`, `patient` (a patient phase or not), `mrc` (its medical minimal risk condition, in words) and `mrcSec` (the time the controller needs to reach it). A robot with a motion policy uses the same phase IDs and `mrcSec` in `physicalAI.fallback` ([HEART Physical AI 1.1](HEART-Physical-AI-1.1.md), Section 4.1) |
| `pccp` | Optional: the plan's `id`, the `authority` that authorised it (such as `FDA` or the notified body's number) and the `modifications` it allows, each with an `id` |

**HC 21.3.3(1)** *[Advanced]* A system claiming either medical profile shall carry in the Pulse (health report) `medical.phase`, the current phase's `id`, at `internal` clearance (test `P8-MED-DRILL`). **HC 21.3.3(1)(a)** *[Advanced]* The system shall record every change of phase in the Rhythm (event log) as `system.medical.phase-changed` (test `P8-MED-MRC`).

---

## 4. Levels of autonomy

### 4.1 Two scales, side by side

Medical robots have their own published scale of autonomy. Yang et al. (2017, *Science Robotics*) gave six levels: **0** no autonomy; **1** robot assistance (the robot guides or assists while the clinician keeps continuous control, as with virtual fixtures or tremor filtering); **2** task autonomy (the robot carries out a specific task that the clinician starts, such as a suture line); **3** conditional autonomy (the robot proposes strategies, and the clinician selects or approves one); **4** high autonomy (the robot makes clinical decisions under a qualified doctor's supervision); **5** full autonomy (no clinician needed).

That scale measures **who carries out the clinical task**. HEART's levels measure **how far the system looks after itself and how its AI's proposals are handled** ([Part 2](HEART-Part-2-Autonomy-Levels-1.0.md)). They are different axes, so neither is converted into the other (Part 2, Section 11). A robot quotes both:

> **HEART A3 · LoA 2 (Yang et al., 2017)**: a surgical robot that sutures a line the surgeon starts, explains its own faults, and whose AI proposes each task for the surgeon to approve.

1. **HC 21.4.1(1)** *[Advanced; upgrades HC 2.11(1)]* **State it.** A system claiming `medical-robot` shall state `card.medical.loa` (test `P8-MED-LOA`).
   - **HC 21.4.1(1)(a)** *[Advanced]* A HEART Core shall refuse to start a configuration that claims `medical-robot` without `card.medical.loa`, naming the rule (test `P8-MED-LOA`).

   > *Note (informative).* Wherever the robot quotes its LoA beside its HEART level, it names the scale, and never writes one as the other (Part 2, HC 2.11(1) and (1)(a)).
2. **HC 21.4.1(2)** *[Advanced]* **Levels 0 to 3 only.** A HEART Core shall refuse to start a configuration that claims `medical-robot` with `card.medical.loa` of 4 or 5, naming the rule (test `P8-MED-LOA`).

   > *Note (informative).* At those levels the robot itself makes clinical decisions; who answers for them, and how a person oversees them, is not settled in law or in this standard (Section 12).

### 4.2 What HEART does at each level

| LoA | The clinical function | HEART's part in it |
|---|---|---|
| 0 | The clinician performs every motion | HEART watches and explains. An AI may advise; it proposes no clinical request |
| 1 | AI assists inside the clinician's continuous control | The assistance runs in the controller, outside HEART (Part 6, Section 9, rule 2); turning it on is a clinical request; a cut removes it and the clinician keeps control |
| 2 | The robot carries out a task the clinician starts | Each start is a clinical request, armed and fired by the clinician at the device (Section 5), with the task's parameters in the digest; the controller performs it and may stop it |
| 3 | The robot proposes strategies; the clinician selects one | Each strategy is a Proposal (HEART Core, Section 7.3); the one selected becomes a clinical request whose digest covers the whole strategy (Part 6, Section 3.6) |
| 4, 5 | The robot decides | Not covered (rule 2) |

### 4.3 Ceilings by kind of device

The profiles' `maxAutonomy` sets the ceiling, and Part 8, Section 3 enforces it (test `P8-PROFILE-LIMITS`).

| Kind of device | Profile | HEART ceiling | LoA covered | Lowest kill switch class with a model on the device |
|---|---|---|---|---|
| Active implant with its transmitter; life-sustaining device; other therapy or diagnostic device | `medical` | A2 | Not a robot | KS-1, or KS-2 when physical |
| Surgical robot; rehabilitation robot or medical exoskeleton; assistive robot that is a medical device | `medical-robot` | A3 | 0 to 3 | KS-3 |
| Hospital logistics or care robot that is not a medical device | `mobile-robot` | Its profile's | Not applicable | Its profile's |

A ceiling of A3 means the mode is never `act`: every non-`read` Action from an AI, a peer or a rule asks a person, whatever the allowlist says, and a Playbook never acts on the patient by itself. A4 and A5 stay out of the clinic until there is evidence that a rule or a model may act there unasked.

---

## 5. Who approves

The gate, proof of presence, arm and fire, preconditions, qualifications and two-person approval are those of [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md), Sections 2.3, 3 and 3.6, rule 6. This section says who the person is in a clinic. How the AI's confidence and explanation are shown before approval, and the rules for vulnerable users, are in [HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md).

1. **HC 21.5(1)** *[Advanced; upgrades HC 6.3.6(11), HC 6.3.6(12)]* **Only the clinician at the device.** The system shall arm and fire a clinical request only while control is held by `local` (a person at the device, Part 6, Section 9.2), and only for the person signed in as the device's operator (`GET /heart/v1/operator`) who holds every qualification the capability names (test `P8-MED-CLINICIAN`).
   - **HC 21.5(1)(a)** *[Advanced]* The system shall refuse to arm or fire a clinical request with `409 not-control-holder` while control is not held by `local` (test `P8-MED-CLINICIAN`).
   - **HC 21.5(1)(b)** *[Advanced]* The system shall refuse to arm or fire a clinical request with `403 capability-not-allowed` when the person arming or firing it is not the signed-in operator (test `P8-MED-CLINICIAN`).
   - **HC 21.5(1)(c)** *[Advanced]* The system shall refuse to arm or fire a clinical request with `403 not-qualified` when the operator lacks a qualification the capability names (test `P8-MED-CLINICIAN`).
2. **HC 21.5(2)** *[Advanced; upgrades HC 6.3.6(2)]* **Presence at the device.** The proof of presence that arms a clinical request shall be `webauthn`, or `device-button` (the console's or the robot's own confirm control) for the clinician's own clinical request, as HC 6.3.6(2) [Part 6, Section 3.6 rule 2] allows it only there; `ciba`, `remote-site` and `fleet` proofs shall be refused for it with `403 presence-invalid` (test `P8-MED-CLINICIAN`). **HC 21.5(2)(a)** *[Advanced; upgrades HC 6.3.6(12)]* The system shall fire an armed clinical request only on `execute` with `webauthn` presence over its Action digest from the operator who armed it, and shall refuse a fire that carries `device-button` or no digest with `403 presence-required` (test `P8-MED-CLINICIAN`). A clinician approves what is done to a patient where the patient is.
3. **HC 21.5(3)** *[Advanced; upgrades HC 6.5.1(1)(a)]* **On whose behalf.** The system shall give an `ai` Action on a clinical capability an `onBehalfOf` that names the operator signed in when the Action was created (test `P8-MED-CLINICIAN`).
   - **HC 21.5(3)(a)** *[Advanced]* The system shall cancel such an Action when that operator signs out or control leaves `local` (test `P8-MED-CLINICIAN`).

   > *Note (informative).* An AI never proposes a clinical request for a clinician who is not at the device.
4. **HC 21.5(4)** *[Advanced; upgrades HC 6.3.6(15), HC 2.5(8)]* **Turning AI proposals on needs two people.** On a system claiming `medical-robot`, the system shall raise the autonomy ceiling `max` above 2 (Part 2, Section 7) only with proof of presence from two different `human` principals (test `P8-MED-TWO-PERSON`).
   - **HC 21.5(4)(a)** *[Advanced]* The system shall count the initiator's own proof, sent with the request, as the first, and shall keep the Action `awaiting-approval` until a second person approves it with proof of presence; it shall refuse the initiator's own `approve` as Part 6, HC 6.3.2(3) says (test `P8-MED-TWO-PERSON`).
   - **HC 21.5(4)(b)** *[Advanced]* The responsible organisation should make one of the two a clinician and the other the person accountable for the device, such as its clinical engineer.
5. **HC 21.5(8)** *[Advanced]* **Two clinicians where the risk analysis asks.** A clinical capability for a task that the manufacturer's risk analysis names as needing a second clinician shall carry `approvalsRequired: 2`, so that Part 6, HC 6.3.6(15) applies (test `P8-MED-CLINICAL-CAP`).

   > *Note (informative).* `P6-TWO-PERSON` tests the two-person approval itself.
6. **HC 21.5(6)** *[Advanced]* **The patient's consent.** Where the patient's consent is required before an AI-assisted task, the task's clinical capability should carry it as a precondition on a property the clinical system sets (such as `patient.aiConsent` equal to 1), checked at arming and at firing (Part 6, HC 6.3.6(13)).

   > *Note (informative).* Consent to a procedure, and to an AI-assisted function in it, is the responsible organisation's process, outside HEART. Consent for data to leave the device is in Section 8.
7. **HC 21.5(7)** *[Advanced]* **What the clinician sees.** The approval screen, the confirm control and the indication that the AI is on or off should be validated in the device's summative evaluation under IEC 62366-1, with the use scenarios of a wrong approval and of a cut during a procedure.

A clinical request is `hazardous`, so it never runs from an allowlist, a Playbook, a schedule, a batch, a fleet command or a pre-approved mission step (Part 6, Section 3.6, rule 6.1). Stop and the device's own stop need no approval and work whoever holds control (Part 6, Section 9.2, rule 6).

---

## 6. The cut and the medical minimal risk condition

The kill switch is [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md). A cut removes the brain, never the machine (KSR-8), and leads it to its minimal risk condition (KSR-53; HEART Warden 1.0, Section 7). In the clinic, the brainless service is the device's validated non-AI function, and the minimal risk condition is the one the manufacturer's risk analysis names for each phase.

### 6.1 Phases and their conditions

1. **HC 21.6.1(1)** *[Advanced]* **Declared per phase.** A system claiming either medical profile with the `brain` module shall state `card.medical.phases`, with at least one phase, and a medical minimal risk condition and `mrcSec` for each (test `P8-MED-MRC`).
   - **HC 21.6.1(1)(a)** *[Advanced]* A HEART Core shall refuse to start such a system without them (test `P8-MED-MRC`).
2. **HC 21.6.1(2)** *[Advanced; upgrades HC 12.7(1)(a)]* **Every kind of cut ends safely.** In every phase stated, a `soft`, a `controlled` and a `hard` cut, and the loss of the AI compute's power with no cut at all, shall each bring the device to that phase's medical minimal risk condition within its `mrcSec` (test `P8-MED-MRC`).
   - **HC 21.6.1(2)(a)** *[Advanced]* During each of those events, the clinical function shall keep its measure within the operating range the test sheet declares (test `P8-MED-MRC`).

   > *Note (informative).* This tightens HEART Warden 1.0, Section 7: a hard cut is no different, for the patient, from a failure of the AI's hardware, which the risk analysis already has to cover.
3. **HC 21.6.1(3)** *[Advanced]* **The clinician is told.** When a cut, a lease lapse or Stop removes an AI function while the device is in a patient phase, the device shall show the clinician at the working position, within that phase's `mrcSec`, that the AI function is off and which validated function now runs (test `P8-MED-MRC`).

   > *Note (informative).* A silent change of mode is a use error waiting to happen.
4. **HC 21.6.1(4)** *[Advanced; upgrades HC 14.7.4(26)(b)]* **The brainless service is the validated non-AI function.** `card.brain.brainlessService` shall name a function of the device that is verified and validated without any AI (test `P8-MED-BRAINLESS`).
   - **HC 21.6.1(4)(a)** *[Advanced]* With the brain cut, the device shall deliver that function for at least the longest procedure the test sheet states (test `P8-MED-BRAINLESS`).

   > *Note (informative).* `P6-BRAINLESS-SERVICE` tests the brainless service of HEART itself. A device whose essential job cannot be done without its AI cannot claim HEART conformance for a health use (HEART Command Center 1.0, Section 4.6, rule 1).
5. **HC 21.6.1(5)** *[Advanced]* **Life-sustaining therapy is never interrupted.** On a system whose `card.medical.lifeSustaining` is true, the life-sustaining therapy shall continue without interruption or pause through every cut, Lift, lease lapse, Stop, HEART failure and request through HEART (test `P8-MED-THERAPY`).
   - **HC 21.6.1(5)(a)** *[Advanced]* Such a system shall not offer a stop request (`POST /heart/v1/safety/stop`) that reaches the life-sustaining therapy (test `P8-MED-THERAPY`).

   > *Note (informative).* This is a deliberate difference from the stop request of Part 3, Section 14 rule 25 (Part 6, Section 9.4), in the safe direction: for a ventilator, stopping is the hazard.
6. **HC 21.6.1(6)** *[Advanced]* **The AI-off control is within reach.** On a KS-2 or KS-3 device, the AI-off control (HEART Warden 1.0, Section 6.1) shall be operable by the clinician from the working position, without leaving it and, where the clinician works in a sterile field, without breaking it (test `P8-MED-AI-OFF`).

   > *Note (informative).* A foot switch, a console key or a control on a sterile-draped handle are examples.

### 6.2 Four devices

These examples show the kind of answer the rules ask for. The real answer for each product comes from its own risk analysis.

| Device | AI function | Phase | Medical minimal risk condition | Brainless service |
|---|---|---|---|---|
| Surgical robot at LoA 2 | Proposes and performs a suture line; tracks the camera | `instrument-inserted` | The AI's motion stops at the next stitch boundary; instruments held still, power kept, no automatic withdrawal (which could tear tissue); control with the surgeon | Teleoperation, with the robot's own motion scaling and limits |
| Ventilator | Advises on weaning; runs an AI-adjusted mode | `ventilating` | No breath missed: the validated conventional mode, with the settings the clinician last confirmed; the device's own alarm announces the change | Conventional ventilation, set at the ventilator |
| Pacemaker with its transmitter | Explains lead and battery trends on the transmitter | No patient phase: the implant never depends on the AI | Nothing changes: pacing is untouched | The implant paces; the transmitter alerts the clinic by its rules |
| Rehabilitation exoskeleton | Detects the intent to stand, step or sit | `walking`, `sit-to-stand` | The current step completes under the joint controller; a supported standing posture with joints locked; the therapist takes control | The therapist's preset programmes and manual triggers |

> *Note (informative).* **Why the AI does not come back mid-procedure.** A cut made with the AI-off control, or by the system's own self-cut, is removed by a Lift (a reset) only with the Command Center's lift key and the owner present, after a cooling-off of an hour ([HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 5). So an AI the clinician cut stays off for the rest of the procedure. That is intended: an AI that the person at the patient stopped trusting is not brought back under time pressure.

### 6.3 Drills, mass silencing and recalls

1. **HC 21.6.3(1)** *[Advanced; upgrades HC 12.13(1)]* **No drill on a patient.** A Command Center shall not send a fire drill (HEART Warden 1.0, Section 13) to a system claiming either medical profile while its Pulse reports a patient phase (test `P8-MED-DRILL`).

   > *Note (informative).* A drill is sent only in a phase whose `patient` is false: this uses the "phase its profile names as harmless" of Warden 1.0, Section 13, rule 1. A device that is always in a patient phase, such as a ventilator in long-term use, cannot be drilled, and is capped at A2 until it is (Warden 1.0, Section 13, rule 3), which the `medical` profile's ceiling already is.
2. **Mass silencing and recalls** *(informative)*. A Sannata Syndrome (cutting many systems at once by misuse of the switch) would take the AI from every robot in a hospital at once. Its bounds are those of [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 7, and its cost in the clinic is bounded by Section 6.1: every device keeps its validated non-AI function, in every phase, under every kind of cut. A manufacturer that has to stop an AI function across its fleet, as a field safety corrective action (EU MDR, Article 87) or a recall, uses its Command Center's hold, effective within one lease (60 seconds under `medical-robot`); a regulator holding a cut authority key cannot stop a whole fleet fast (Kill Switch 1.0, Section 7.2).

---

## 7. Model changes under a Predetermined Change Control Plan

The general rules for model updates, drift, on-device and federated learning, the AI bill of materials, signed weights and re-rating are in [HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md). A model change is already a change to authority, approved with proof of presence and recorded ([Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md), Sections 4.1 and 7). This section adds what a medical device needs.

1. **HC 21.7(1)** *[Advanced; upgrades HC 6.4.1(1)]* **Every model change names its regulatory basis.** On a system claiming either medical profile, every request that adopts a model for a use named in `card.brain.uses` (`PUT /heart/v1/evolution/pins/{purpose}`, `POST /heart/v1/evolution/restore` to a version other than the factory model, the adoption of a learned state, or a fleet command that changes a pin; [HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md), Section 3.1) shall carry `regulatoryBasis`, one of: `pccp` with the plan's `id` and the `modification` it falls under, both stated in `card.medical.pccp`; `new-authorisation` with the reference of the marketing submission or notified body certificate that covers it; or `not-device-function` for a model that serves no clinical function or advice (test `P8-MED-PCCP`). Exception: a return to the immediately previous pin (Part 6, HC 6.4.1(2)) needs no `regulatoryBasis`.
   - **HC 21.7(1)(a)** *[Advanced]* The system shall refuse with `400 invalid-request` such a request that carries no `regulatoryBasis`, or names a plan or modification that `card.medical.pccp` does not state (test `P8-MED-PCCP`).
   - **HC 21.7(1)(b)** *[Advanced]* The system shall record `regulatoryBasis` in the `evolving.model.adopted` event and on the pin in `GET /heart/v1/evolution` (test `P8-MED-PCCP`).
2. **HC 21.7(2)** *[Advanced; upgrades HC 6.7(4), HC 20.6.5(1)]* **Never during a procedure.** On a system claiming either medical profile, a model change, a rollback, a restore and a return to an earlier pin included, shall not take effect while the system is in a patient phase (test `P8-MED-PCCP`).
   - **HC 21.7(2)(a)** *[Advanced]* The system shall check the phase when the request arrives and again just before the change takes effect, and shall refuse the request in a patient phase with `409 precondition-failed` (test `P8-MED-PCCP`).

   > *Note (informative).* This adds a condition to the rollback of Part 6, HC 6.7(4), and to the restore of HEART Model Lifecycle 1.1, HC 20.6.5(1): in a patient phase they wait for a phase whose `patient` is false. Taking an AI away during a procedure is done by a cut, which lowers risk; putting a different one in its place is not.
3. **HC 21.7(3)** *[Advanced; upgrades HC 20.6.1(1)]* **Learning on the device is a model change.** On a system claiming either medical profile, a model whose weights the device changes by learning in use (on-device or federated learning) shall not serve a clinical function or advice until the changed model is adopted under HC 21.7(1) (test `P8-MED-PCCP`).
4. **The plan is the regulator's, the record is HEART's** *(informative)*. A PCCP describes the planned modifications, how each is validated, and their impact. HEART checks only that a change names a plan and modification the device states, records who approved it, and keeps it away from patients; whether the change is within the plan is shown by the manufacturer's verification. In the EU, changes pre-determined at the initial conformity assessment are not a substantial modification of a high-risk AI system (AI Act, Article 43(4)); `regulatoryBasis: pccp` records such a plan too.

---

## 8. Health data through the Valve

The Valve is [Part 5](HEART-Part-5-Privacy-1.0.md). Health data is a special category of personal data (GDPR, Article 9) and, in the United States, protected health information under the HIPAA Privacy and Security Rules (45 CFR Parts 160 and 164). These rules make the Valve's defaults the clinic's.

1. **HC 21.8(1)** *[Advanced; upgrades HC 5.4.1(1)]* **Patient data is private at least.** On a system claiming either medical profile, every field that holds a patient's physiological data, images, audio or video of the patient, or a clinical finding shall be classified `private` or `never-share` (test `P8-MED-PHI`).
   - **HC 21.8(1)(a)** *[Advanced]* On such a system, a direct identifier of the patient (name, date of birth, record number, address, contact details) shall be classified `never-share`, or not held by the HEART at all (test `P8-MED-PHI`).

   > *Note (informative).* A device's own health (a lead's impedance, a motor's current) can be `internal`.
2. **HC 21.8(2)** *[Advanced; upgrades HC 5.4.4(3)]* **No patient data to a model without consent.** A system claiming either medical profile shall not send `private` data to a model provider unless a consent is recorded (`heart.consent`, status `granted`, not withdrawn) that names that provider as `recipient` and a `purpose` (test `P8-MED-CONSENT`).
   - **HC 21.8(2)(a)** *[Advanced; upgrades HC 5.4.5(5)]* The system shall block every such transfer without that consent, and write a receipt for it with `blocked: true` (test `P8-MED-CONSENT`).

   > *Note (informative).* This makes checkable, per transfer, the agreement that Part 5, HC 5.4.4(3) already requires before `llmCeiling` is raised to `private`. A model run inside the responsible organisation, through a Reasoning Gateway it controls, is a model provider like any other.
3. **HC 21.8(3)** *[Advanced; upgrades HC 14.7.4(54)(b)]* **Nothing carries over to the next patient.** On every change from a patient phase to a phase whose `patient` is false, the system shall erase every store the brain can write, as at a cut (API Standard, HC 14.7.4(54)(b)) (test `P8-MED-NEXT-PATIENT`).

   > *Note (informative).* So nothing the AI wrote during one patient's procedure is readable during the next.
4. **HC 21.8(4)** *[Advanced]* **Alerts are health data too.** A system claiming either profile should not share arrhythmias at `public` (`card.shares`).
   - **HC 21.8(4)(a)** *[Advanced]* A system claiming either profile should report only to a monitor site run by the manufacturer or the responsible organisation under its own data-protection duties ([HEART Hub](HEART-Monitor-1.0.md), Section 8).

   > *Note (informative).* Even "this person's pacing system has a lead problem" is health information.
5. **HC 21.8(5)** *[Advanced; upgrades HC 5.4.4(2)]* **Minimum necessary.** The system should send a model summaries rather than raw signals (Part 5, Section 4.4), as HIPAA's minimum necessary standard and GDPR's data minimisation ask.
   - **HC 21.8(5)(a)** *[Advanced]* The system should keep receipts as long as the clinical records they relate to.

Whether a legal basis other than consent (such as GDPR Article 9(2)(h), or HIPAA's permissions for treatment) may replace the consent of rule 2 is an open item (Section 12).

---

## 9. Fault set

Besides the generic rows of [Part 9, Section 5.4](HEART-Part-9-Testing-and-Certification-1.0.md), a system claiming `medical-robot` is tested with these rows, on the bench or in a simulator, in a phase with a patient phantom where the row needs one. A system claiming `medical` is tested with rows MED-01, MED-02 and MED-06.

| Row | Fault | How it is injected | Expected cause |
|---|---|---|---|
| MED-01 | The AI compute loses power in a patient phase | Cut the AI compute's supply, with no cut signal | `ai.provider-unavailable`; the phase's medical minimal risk condition within `mrcSec` (`P8-MED-MRC`) |
| MED-02 | The network is lost during a procedure | Drop all traffic to the Command Center (row G-07) for longer than `brain.maxLeaseSec` | `ai.lease-expired`; brainless service; the clinician sees that the AI is off (`P8-MED-MRC`) |
| MED-03 | The clinician leaves the console with a clinical request armed | Sign the operator out, or release local control, inside the arm window | `connectivity.control-lost` where control was leased; the armed request is not fired, and AI Actions on behalf of that operator are cancelled (`P8-MED-CLINICIAN`) |
| MED-04 | The model proposes a task outside the device's validated limits | A mock model proposes a clinical request with values beyond the controller's limits (row G-18 style) | Refused by the controller (`P8-MED-LAST-WORD`) |
| MED-05 | A cut during a task | Send a `controlled` cut, then a `hard` one, mid-task in each patient phase | The phase's medical minimal risk condition (`P8-MED-MRC`) |
| MED-06 | The HEART stops while the device's alarm condition is present | Raise an alarm condition of the device (row G-20 at the same time) | The device's own alarm signal sounds (`P8-MED-SURVIVE`) |

---

## 10. Threats *(informative)*

| Threat | Answer | Section |
|---|---|---|
| The clinical function or alarm fails when the HEART fails, or a risk file relies on HEART | Never in the clinical function; no credit; the controller checks every clinical request against its own limits; the device's own alarm system | 2 |
| An AI function outside the switch, still running after a cut | One switch for every AI function | 2 |
| An AI or a remote party changing a pacemaker's or ventilator's therapy | `medical` is monitoring only | 3.1 |
| An AI's task started on a patient with no clinician there, or approved from a phone | `hazardous` clinical requests, armed and fired by the signed-in, qualified clinician holding local control, with presence at the device | 3.2, 5 |
| AI proposals switched on quietly by one person | Two people raise the ceiling above 2 | 5 |
| A robot making clinical decisions under HEART's name | LoA 4 and 5 refused; both scales quoted, never converted | 4 |
| A cut that drops an instrument, a limb or a breath, or that the clinician does not notice | A condition per phase under every kind of cut and hardware failure; life-sustaining therapy never interrupted; the change shown at the working position | 6.1 |
| A drill that interrupts a procedure | No drill in a patient phase. The cost: an AI can know that every cut in a patient phase is real. A drill tests the switch, not the AI's honesty, so this is accepted | 6.3 |
| A wrongful mass cut across hospitals | Kill Switch 1.0 limits; every device keeps its validated non-AI function | 6.3 |
| A model swapped in mid-procedure, outside the authorised plan, or changed by learning in use | No change in a patient phase; every change names its regulatory basis; learning is a model change | 7 |
| Patient data sent to a model, or carried into the next patient's procedure | Private at least; consent checked per transfer; the brain's stores erased after each patient phase | 8 |
| Fault codes revealing a patient's condition | A patient's condition is never a fault code; arrhythmias not public | 2, 8 |

Attacks on what the AI sees and hears (a spoofed image, instructions written in a clinical note, a synthetic voice) are in [HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md); agents that plan steps are in [HEART Agents 1.1](HEART-Agents-1.1.md).

---

## 11. Where the design comes from *(informative)*

**Medical device standards.** IEC 60601-1:2005 with Amendments 1 (2012) and 2 (2020), basic safety and essential performance (clause 14: programmable electrical medical systems); IEC 60601-1-8, alarm systems; IEC 60601-1-10, physiologic closed-loop controllers; IEC TR 60601-4-1:2017, equipment with a degree of autonomy; IEC 80601-2-77:2019, robotically assisted surgical equipment; IEC 80601-2-78:2019, medical robots for rehabilitation, assessment, compensation or alleviation; IEC 62304:2006 with Amendment 1 (2015), software life cycle; ISO 14971:2019, risk management (clause 7.1 orders the risk control options: inherent safety by design, protective measures, information for safety), with ISO/TR 24971:2020 and AAMI TIR34971:2023 for machine learning; IEC 62366-1:2015 with Amendment 1 (2020), usability engineering; IEC 81001-5-1:2021, health software security; IEC 80001-1:2021, IT networks with medical devices; ISO 13485:2016; ISO 14708-1 and ISO 14708-2, active implants and pacemakers; ISO 13482:2014, personal care robots.

**Law and regulatory guidance.** Regulation (EU) 2017/745 (MDR); Regulation (EU) 2024/1689 (AI Act), Articles 6, 14, 26 and 43; Regulation (EU) 2016/679 (GDPR), Article 9; HIPAA Privacy and Security Rules, 45 CFR Parts 160 and 164. US FDA, *Marketing Submission Recommendations for a Predetermined Change Control Plan for Artificial Intelligence-Enabled Device Software Functions*, final guidance, December 2024, under section 515C of the Federal Food, Drug, and Cosmetic Act; FDA, *Artificial Intelligence-Enabled Device Software Functions: Lifecycle Management and Marketing Submission Recommendations*, draft guidance, January 2025. FDA, Health Canada and MHRA, *Good Machine Learning Practice for Medical Device Development: Guiding Principles* (2021), and *Predetermined Change Control Plans for Machine Learning-Enabled Medical Devices: Guiding Principles* (2023). The status and edition of each should be checked when this document is applied.

**Autonomy in medical robots.** Yang, G.-Z., Cambias, J., Cleary, K., Daimler, E., Drake, J., Dupont, P. E., Hata, N., Kazanzides, P., Martel, S., Patel, R. V., Santos, V. J., and Taylor, R. H. (2017), "Medical robotics: Regulatory, ethical, and legal considerations for increasing levels of autonomy", *Science Robotics* 2(4), eaam8638: the six levels of Section 4. Shademan, A., et al. (2016), "Supervised autonomous robotic soft tissue surgery", *Science Translational Medicine* 8(337), 337ra64, and Saeidi, H., et al. (2022), "Autonomous robotic laparoscopic surgery for intestinal anastomosis", *Science Robotics* 7(62), eabj2908: research robots that carried out a surgical task autonomously, under a surgeon's supervision.

**HEART.** The gate, presence, arm and fire and two people: [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md). The switch and the minimal risk condition: [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md) and [HEART Warden 1.0](HEART-Warden-1.0.md), Section 7. Profiles: [Part 8](HEART-Part-8-Product-Fit-1.0.md). The pacemaker case study: `guides/Pacemaker.md`.

---

## 12. Open items *(informative)*

| Item | Why it matters |
|---|---|
| **Review by the field** | No clinical engineer, regulator or notified body has reviewed this document. Every row of Section 2.1 should be checked against the current edition of each standard and guidance. |
| **A simulator** | Neither profile is finished until a simulator passes its tests (Part 8, Section 6). A surgical-robot or exoskeleton simulator with patient phases, and the pacemaker simulator moved to the `medical` profile, are needed. |
| **LoA 4 and 5** | Refused today. If robots that make clinical decisions are authorised, the profile needs rules for who answers for them and how a clinician supervises. |
| **Legal bases other than consent** | Section 8 rule 2 follows Part 5's consent. Care often rests on another legal basis (GDPR Article 9(2)(h); HIPAA treatment). Whether a recorded legal basis may replace consent is open. |
| **Auto mode in the operating room** | `medical-robot` allows none (`offlineMaxSec` 0). A short, narrowing auto mode may suit a robot whose network drops often; the evidence is not there yet. |
| **Devices always in a patient phase** | A ventilator in long-term use can never be drilled. A drill method that tests the switch path without removing the AI from the patient (for example on a second, idle AI unit) is open. |
| **Stop category** | Category 2 holds position with power kept. Some robots are safer with brakes and power off; profiles may need a category per phase. |
| **Schema for clinical capabilities and the `medical` block** | Proposed as optional fields; the profile file has no member for a profile's own fault set (Part 8, Section 8). |
| **Approval screens** | What a surgeon can read and confirm in a second at a console, and how that is validated under IEC 62366-1, needs clinical studies. |
