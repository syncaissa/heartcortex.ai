# HEART-CORTEX Part 1: Basics

**What HEART-CORTEX is, and what its words mean**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.0 (candidate)
**Track:** Track 1: "In one minute", Sections 1, 2, 4 to 7 and 10. Track 2 adds Section 8. Track 3 adds Section 9. Sections 3 and 11 to 13 are background.

> **Status:** HEART-CORTEX 1.0 Candidate. Normative, except "In one minute" and Sections 1 to 4, 6 to 9 and 11 to 13 (informative). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

---

## In one minute *(informative)*

**HEART-CORTEX** is an open standard that gives any product, such as an app, an appliance or a machine, a small built-in helper that:

1. **knows** what is happening inside the product, and
2. **cares** for it: spots problems, explains them, fixes what it safely can, and asks a person about the rest.

Its name has two halves:

- **HEART**: Holistic Evolving AI for Reconnaissance & Tending
- **CORTEX**: Control and Oversight of Reasoning, Trust and EXecution

HEART keeps a product healthy; CORTEX keeps people in control of its AI. In technical text the standard is called HEART for short. In engineering terms, a HEART is a monitoring and remediation agent inside the product, and a policy enforcement point between any AI and the product's commands.

HEART gives some ordinary engineering ideas short names of its own, such as Pulse (health report) and Arrhythmia (alarm). Those names are on the wire, so they stay. Section 5.8 maps each one to its standard engineering term.

Every HEART speaks **the same language**. So one tool can ask *any* HEART product "how are you?", "what can you do?" and "what data did you share?", and understand the answer.

HEART does **not** need an AI model to do its basic job. Most of what a product needs to know about itself is already written down, so rules and lookups do most of the work. An AI model, local or in the cloud, is an optional extra.

This part explains the idea, defines the words and says what conformance means (Section 14). It takes about 15 minutes. To find what else to read, start at [Start Here](HEART-Start-Here.md).

---

## 1. The problem HEART solves *(informative)*

Think about the products around you: a phone app, a washing machine, a car, a factory robot, a website.

When something goes wrong inside them, three things are usually true:

1. **They don't tell you clearly.** You find out when the product stops working, or from a cryptic error code.
2. **Each one is different.** A washing machine and a web app share no common way to say "I'm unwell". Every company invents its own.
3. **AI is being added one product at a time**, each in its own way. Nobody can easily check what an AI-powered product did, why, or what data it sent away.

HEART fixes this by giving every product the same small part, with the same language, rules and privacy controls.

### A comparison: OBD-II in cars

Since 1996, every car sold in the USA has had a standard diagnostic port, called OBD-II. Any mechanic can plug in any reader and get standard fault codes. For example, code P0300 means "engine misfire" on every car, whatever the brand.

HEART aims to do the same for **every digital and physical system**, and it goes further. A HEART does not only report its faults. It also explains them, can fix the safe ones, and proves what data it shared.

---

## 2. The big idea *(informative)*

### First it knows, then it cares

A HEART has two jobs, in this order:

| Job | Engineering term | What it means |
|---|---|---|
| **Know** | Monitoring | Keep a live picture of everything inside the product: its parts, its state, its events, its health. |
| **Care** | Remediation (HEART calls it Tending) | Act on that picture: protect, fix, explain, and ask a person when needed. |

### It lives inside the product

The HEART is part of the product itself, not a separate service somewhere else. It runs beside the product's main program as a small, separate piece of software. Engineers call this a *sidecar*. If the HEART crashes, the product carries on normally.

### Intelligence is optional

A HEART uses the simplest way of thinking that works: fixed rules (Reflex: "if the disk is full, raise an alert"), then lookups in a built-in list of operations (Recall), and only then a local or cloud AI model (Part 7, Section 5). The first two need no AI and no internet, so a HEART still works when the internet is down.

---

## 3. What the name means *(informative)*

HEART is an acronym: **H**olistic (sees the whole system), **E**volving (learned rules and regression-tested model updates), **AI** (may use AI models), **R**econnaissance (monitoring) and **T**ending (remediation). Some message names (Pulse, Rhythm, Arrhythmia) come from the same picture of a heart; Section 5.8 gives their plain meanings.

---

## 4. What HEART is not *(informative)*

Being clear about limits avoids confusion later.

| HEART is **not** | Because |
|---|---|
| **A safety system** | It stays out of emergency stops, overheat cut-outs and similar protection, which keep working even if the HEART is broken or hacked. The rules are Part 2, HC 2.5(11) and HC 2.5(12), and Part 6, Section 9. |
| **A control system** | It does not run motors or keep temperatures steady. The product's own controller does that. HEART watches, advises and acts through the product's normal commands. |
| **An AI model** | It can *use* AI models, but it works without one. |
| **A cloud service** | It runs inside the product. A cloud is optional. |
| **A replacement for other standards** | It builds on existing standards and works beside them (Section 10). |
| **A certificate of safety or legal compliance** | It can provide evidence for those, but it does not replace them. |

---

## 5. The words

These are the words used across all parts of HEART. Each is defined here once. Other parts use them with exactly these meanings.

### 5.1 Who and what

| Word | Meaning | Example |
|---|---|---|
| **System** | Any product that carries a HEART. Short for *HEART-Embedded System*. | An air conditioner, a photo app |
| **HEART** | The built-in part that knows and cares for its system. | |
| **HEART Core** | The small program that runs the HEART inside a product (Part 7). | |
| **Owner** | The person or organisation responsible for a system. They set its rules. | A homeowner, a factory, a software company |
| **Consumer** | Anything that talks to a HEART from outside. | A dashboard, a phone app, an AI assistant |
| **Peer** | A system talking to another system. | A building controller asking an air conditioner how it is |
| **HEART Gateway** | A gateway: one address that serves many systems, so thousands of devices can share one network port (Part 4). | A building's central controller |
| **Component** | A part inside a system. | A sensor, a compressor, a database, a plug-in |

### 5.2 What a HEART says

A HEART tells the outside world about itself through a small set of message types.

| Word | Meaning | Example |
|---|---|---|
| **Card** | The device description: what the system is, what it can do and what it shares. Read once. | *"I am the CoolAir AC Controller, version 0.1. I can recalibrate sensors."* |
| **Pulse** | The health report: a short, regular "I'm alive, and this is how I am" message (a heartbeat). | *"Status: healthy."* |
| **Vitals** | The health metrics inside a Pulse. | Error rate, memory use |
| **Status** | One word for overall health: `healthy`, `degraded`, `failing` or `unknown`. | `degraded` |
| **Rhythm** | The event log: everything that happened, in order. | *"10:02 compressor started. 10:05 compressor stopped."* |
| **Arrhythmia** | An alarm: an alert that something is wrong. | *"Compressor short cycling."* |
| **Flatline** | Loss of heartbeat (a liveness timeout): no Pulse has arrived for more than three Pulse intervals (`intervalSec`, 60 seconds by default), so the system is treated as `unknown` (Part 3, Section 3.2). | |
| **Receipt** | An audit record proving what data left the system, to whom, and why. | *"Sent a 2 KB summary to the AI provider for diagnosis."* |

### 5.3 What a HEART does

| Word | Meaning | Example |
|---|---|---|
| **Capability** | Something a system can be asked to do. | `recalibrate_sensor`, `clear_cache` |
| **Action** | One request to carry out a capability, tracked from start to finish. | *"Recalibrate the room sensor, requested at 10:15, approved at 10:16, succeeded."* |
| **Tending** | Remediation: everything the HEART does to look after its system. | Noticing a fault, fixing it, reporting it |
| **Playbook** | An event-condition-action rule a person adopts in advance: *"when this happens, do that."* | *"If the disk is over 95% full, clear the cache."* |
| **Approval gate** | The policy enforcement point every action passes before it runs. It decides whether a person has to say yes (Part 6). | |
| **Initiator** | Who or what started an Action: `human` (a person), `ai` (an AI model, an AI agent, or anything interpreted from plain language), `peer` (another system) or `rule` (an adopted Playbook). It comes from the caller's login token, never from the caller's own say-so (Parts 4 and 6). | |
| **Proof of presence** | Evidence, bound to one Action's **digest** (a SHA-256 fingerprint of exactly what it will do), that a real person approved that exact Action. A login alone is not proof of presence (Part 6). | A passkey confirmation on a phone |
| **Autonomy ceiling** (`max`) | The highest current level a person allows on a Full system (or a system with the `control` module): a whole number from 0 to 5, set with `PUT /heart/v1/tending/autonomy` (Part 2, Section 7). | `max: 2` after Stop |
| **Mode** | What a Full system may do on its own at its current level, derived from that level and never set: `observe` (0 to 2), `suggest` (3) or `act` (4 and 5) (Part 2, HC 2.7(5)). | |
| **Guard** | An interlock: a condition the system checks just before it sends a command, whoever asked, such as "only when idle". A guard that cannot be checked counts as failed (Part 6). | `maxPerHour: 60` |
| **Envelope** | The operating limits an allowlist entry or a Playbook puts on automatic changes: the lowest and highest value of each argument, the largest step, and how often (Part 6, HEART Core). | Set-point between 20 and 26 °C, at most 1 °C per step |
| **Proposal** | A candidate change from an untrusted proposer, an AI model ("brain"). It changes nothing until it becomes an Action and passes the gate (HEART Core). | |
| **Trial** | A supervised change with automatic rollback: a Proposal carried out in small, watched steps, with the undo agreed in advance (HEART Core). | |
| **Allowlist** | The owner's list of `write` actions that may run without asking each time. Each entry names one target, the initiator kinds it applies to (`rule`, `ai`, `peer`) and, for a target with input values, an envelope. It never holds a `destructive` action (Part 6). | `clear_cache` for `rule`; `factory_reset` can never be on it. |
| **Stop** | An inhibit of all automatic action, not of the machine: it sets `max` to 2 or below and sets `stoppedAt` (Part 2, Rule 1). | |
| **Start again** | The end of a Stop: a person raises `max` again and `stoppedAt` is cleared (Part 2, HC 2.7(8)). | |
| **Escalate** | Hand a problem to a person, because the HEART cannot or may not fix it. | A notification to the installer |
| **Judgement** | The confidence and out-of-domain flag on an AI's proposal, and what the Core makes of them. Confidence only ever makes an AI ask a person ([HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md)). | *"Confidence high, in domain: kept 91 times in 100 in testing."* |
| **Brief** | What a person sees before approving an AI's proposal, built by the HEART from a fixed template, not by the AI (HEART AI Judgement and People 1.1). | *"What will happen, can it be undone, why, evidence, how sure, expected effect, alternatives."* |
| **Care status** | A mark on a person's login, `child` or `assisted`, that changes who may approve, never how strong the proof is (HEART AI Judgement and People 1.1). | |

### 5.4 How risky an action is

Every action has a **risk**, so the approval gate knows how careful to be.

| Risk | Meaning | Example |
|---|---|---|
| `read` | Looks only. Changes nothing. | Read a temperature |
| `write` | Changes something that can be undone. | Change a setting, clear a cache |
| `destructive` | Hard or impossible to undo. | Delete data, reset to factory settings |
| `hazardous` | Could hurt a person, or damage the machine or its surroundings beyond repair. Always physical, and never carried out in one step (Part 6, Sections 2.1 and 9.3). | Start moving near people, lift a load, open a valve under pressure, fire a thruster |

These four values are the `risk` values of the schemas (`schemas/1.1/common.schema.json`) and of the OpenAPI file (`x-heart-risk`).

An action that affects the real world, by moving, heating, powering or switching something, is marked **physical**. When an AI or another system asks for a physical action, it is always treated as `destructive` (or `hazardous`, if it is).

### 5.5 Privacy

| Word | Meaning |
|---|---|
| **Valve** | The data-egress filter: the part of the HEART that controls what data may leave the system ([Part 5](HEART-Part-5-Privacy-1.0.md), Section 4, whose rule numbers API Standard Section 4 keeps). |
| **Privacy level** | How sensitive a piece of data is. Every piece of data has one: `public` (anyone), `internal` (the owner's own people and tools), `private` (named people, for a stated reason, with consent where it concerns a person) or `never-share` (never leaves the system). |
| **Clearance** | The highest privacy level a particular consumer is allowed to receive. |
| **Fail closed** | If the HEART is unsure how private something is, it treats it as `private`. If it is unsure whether an action is allowed, it does not run it. |

### 5.6 Levels and fit

| Word | Meaning |
|---|---|
| **Autonomy Level** | How much a system does on its own, from **A0** (nothing) to **A5** (fixes new problems within limits). See Part 2. |
| **Promised level** and **current level** | The level a system is built and tested for (in its Card: `card.autonomy.level`, and per area `card.autonomy.higher`), and the level it delivers right now (in its Pulse: `autonomy.current`, the lowest of `max`, the promised level and what it can deliver now) (Part 2, Section 7). |
| **Headline level** | The promised level a system reaches everywhere, its main job included: `card.autonomy.level`, from A1 to A5 (Part 2, Section 6). |
| **`limitedBy`** | The reason the current level is below the promised level: `stopped`, `no-model`, `no-network`, `budget`, `degraded` or `brain-cut` (Part 2, HC 2.7(1)(a)). |
| **Minimum Tending** | Autonomy Level A1: notice a fault of the main job, change the status, raise an alert, explain it and tell a person, with no AI model and no internet (Part 2, A1). |
| **Main job** | What the product is for, as its test sheet names it, such as cooling for an air conditioner (Part 2, A1; Part 9, Section 5.1). |
| **Time to notice** | The longest time, stated on the test sheet, from the start of a fault to its alert (Part 2, A1; Part 9, Section 5.1). |
| **Owner's route** | The notification route the owner chose for alerts, such as an app notification, an email or a building dashboard, named on the test sheet (Part 2, A1 point 5). |
| **Test sheet** | The maker's statement, before testing, of what is tested: main job, time to notice, fixable faults, owner's route, target rates and test setup (Part 9, Section 5.1). |
| **Fault set** | The list of faults a tester causes, generic rows and the rows of each claimed profile (Part 9, Section 5.4). |
| **Safety function** | A function that keeps people or the machine from harm, such as an emergency stop, an overheat cut-out, a pressure trip or a safety PLC. A HEART is never part of one (Part 2, Rule 4). |
| **Area** | Where an Autonomy Level applies: a standard area such as `connectivity`, or a named component. For example, *"A4 for connectivity and storage"* (Part 2). |
| **Scope (permission)** | A named right carried in a login token, such as `heart.read` or `heart.approve`. It says what a caller may *do*; clearance says what it may *see* (Part 4). Not to be confused with **Area**. |
| **Feature Set** | How much of the HEART API a system offers: **Basic**, **Connected** or **Full** (Part 3). The Card states it in `featureSet` (`basic`, `connected` or `full`). A Card that carries only `level` is read as if it said `featureSet` (`card.schema.json`); the word "level" alone always means the Autonomy Level. |
| **Module** | An optional group of features a system may add, such as `inventory` or `software` updates. |
| **Profile** | A ready-made set of names, alerts and limits for one kind of product, such as air conditioners or medical devices (Part 8). |
| **Custom definition** | A product's own description of a special command, and how to carry it out with the device's own protocol (Part 8). |
| **Conform** | To meet every requirement for something you claim, and pass its tests (Part 9). |

**The scales in HEART.** HEART has a few graded scales. Each measures one thing, and each has one name. Only the Autonomy Level is called a "level".

| Scale | Values | What it measures | Who sets it |
|---|---|---|---|
| **Feature Set** | Basic, Connected, Full (`card.featureSet`) | How much of the HEART API a system offers | The maker, in the Card, and the Part 9 tests prove it (Section 14.1) |
| **Autonomy Level** | A0 to A5: promised, ceiling `max` and current | How much a system does on its own | The maker promises; a person sets `max`; the system works out `current` (Part 2, Section 7) |
| **Mode** | `observe`, `suggest`, `act` | What the system may do at its current level | Nobody: it follows from `current` (Part 2, Section 7) |
| **Core class** | Core-S, Core-M, Core-L | How big a computer the HEART Core runs on | The maker, by the hardware it builds on (Core Standard 8) |
| **Intelligence tier** | Reflex, Recall, Local, Cloud | How the HEART Core understands a request | The maker chooses the tiers on board. The Core uses the lowest one that can answer, and steps down by itself (Core Standard 5) |
| **Privacy level** | `public`, `internal`, `private`, `never-share` | How sensitive a piece of data is | The schema, then the owner's classifications, which may only raise it (API Standard 4) |
| **Track** | Track 1, Track 2, Track 3 | Which parts of the standard to read | The reader, for the product at hand. A track is never claimed ([Start Here](HEART-Start-Here.md)) |
| **Modules** | `control`, `properties`, `lifecycle` and the others | Optional features beyond the Feature Set | The maker, in `card.modules` (Section 14.1; API Standard 13) |

### 5.7 The requirement words

All HEART parts use these words as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause. A numbered clause starts with its permanent number, `HC <document>.<section>(<n>)`, and its tier, Basic or Advanced; [HC-RULES.md](HC-RULES.md) lists every clause.

| Word | Meaning |
|---|---|
| "shall" / "shall not" | Required. No exceptions. |
| "should" / "should not" | Do this unless you have a good reason, and know what you lose. |
| "may" | Allowed, but optional. |

Part 1 sets no requirements beyond the conformance rules of Section 14.

### 5.8 HEART terms and standard engineering terms

HEART names some ordinary engineering ideas in its own words. The HEART words stay, because many are on the wire (message types, field names, module and tag names). This table gives the standard term for each, and where the HEART term is defined. Other documents point here. Where no standard term fits, the table says so.

| HEART term | Standard engineering term | Where defined |
|---|---|---|
| **HEART** (in a product) | Embedded monitoring and remediation agent (a sidecar), and the policy enforcement point, or reference monitor (Anderson, 1972), between any AI and the product's commands | Section 5.1; Part 7 |
| **HEART Core** | The reference runtime of a HEART | Part 7 |
| **Brain** | An AI model or planner, treated as an untrusted proposer; beside the HEART it forms a simplex architecture (Sha, 2001) | Part 7, Section 7.1; Design Note 1; Kill Switch 1.0, Section 1.2 |
| **Reconnaissance** (`reconnaissance` in the Pulse; OpenAPI tag) | Monitoring; the system's current state and health metrics | Part 3, Section 3.2 |
| **Antaryami** | Alias only, for the Core's state monitor (its runtime model of the system). Not used in normative text | Part 7, Section 3 |
| **Tending** (also the `Tending` OpenAPI tag) | Remediation; supervisory self-healing control (the plan and execute steps of IBM's MAPE-K loop) | Section 5.3; Part 2; Part 7, Section 7 |
| **Minimum Tending** | Minimum fault detection, annunciation and escalation, with no model and no network | Part 2, A1 |
| **Evolving** (`evolving` module; OpenAPI tag) | Model lifecycle management: pinned model versions, regression tests before a new model is used, rollback | Part 6, Section 7 |
| **Learned Playbook** | A learned rule: an event-condition-action rule derived from a kept change, adopted by a person | Part 7, Section 7.6 |
| **Circulation** (Rhythm category, OpenAPI tag) | System-to-system messaging (inbox and webhook subscriptions) | API Standard, Section 8; Part 4, Section 8 |
| **Card** | Device description (self-description document), like a W3C WoT Thing Description | Part 3, Section 3.1 |
| **Pulse** | Health report; heartbeat message | Part 3, Section 3.2; API Standard 5.3 |
| **Vitals** | Health metrics | Part 3, Section 3.2 |
| **Rhythm** | Event log: ordered, append-only, with sequence numbers | Part 3, Section 3.3; API Standard 5.4 |
| **Arrhythmia** | Alarm, in the ISA-18.2 and IEC 62682 sense (raise, acknowledge, shelve, resolve) | Part 3, Section 3.4; API Standard 5.1 |
| **Flatline** | Loss of heartbeat: a liveness (watchdog) timeout of three intervals, as BFD's detection multiplier (RFC 5880) | Part 3, Section 3.2; API Standard 5.3 |
| **Receipt** | Data-egress audit record | Part 3, Section 3.7; Part 5 |
| **Valve** | Data-egress filter: the policy enforcement point for data leaving the system | Section 5.5; Part 5 |
| **Evolution** (message) | Model registry entry: pinned models, candidates and regression results | Part 3, Section 3.8 |
| **Approval gate** | Policy enforcement point for actions; human-in-the-loop authorisation | Part 6, Section 2 |
| **Proof of presence** | User verification bound to the transaction (transaction confirmation, as in FIDO2/WebAuthn) | Part 6, Section 3 |
| **Allowlist** | Pre-authorised action list | Part 6, Section 2.3 |
| **Guard** | Interlock; precondition checked at the moment of the command | Part 6, Section 9.1 |
| **Envelope** | Operating envelope: value, step and rate limits | Part 7, Section 7.4 |
| **Stop** | Inhibit of automatic action (not a machine stop or an emergency stop) | Part 2, Rule 1 |
| **Autonomy Level**, **Area** | Level of automation (Sheridan and Verplank, 1978; SAE J3016), and its operational design domain | Part 2 |
| **Autonomy ceiling** (`max`), **Mode** | A person's limit on the level of automation; the operating mode derived from the current level | Part 2, Section 7 |
| **Promised level**, **headline level** | The rated (declared) level of automation, per operational design domain; its minimum over all domains | Section 5.6; Part 2, Sections 6 and 7 |
| **Current level**, **`limitedBy`** | The level of automation available now (degraded mode), and the reason code for the degradation | Section 5.6; Part 2, Section 7 |
| **Start again** | Reset of the automation inhibit (restart permissive given by a person) | Section 5.3; Part 2, Section 7 |
| **Main job** | Primary (essential) function of the product | Section 5.6; Part 9, Section 5.1 |
| **Time to notice** | Fault detection time (detection latency bound) | Section 5.6; Part 9, Section 5.1 |
| **Owner's route**, **Escalate** | Notification channel; escalation to a person (alarm annunciation to an operator) | Sections 5.3 and 5.6; Part 2, A1 |
| **Test sheet** | Implementation conformance statement (ICS) and test configuration | Section 5.6; Part 9, Section 5.1 |
| **Fault set** | Fault-injection catalogue | Section 5.6; Part 9, Section 5.4 |
| **Safety function** | Safety function in the IEC 61508 sense (safety-related system) | Section 5.6; Part 2, Rule 4; Part 6, Section 9 |
| **System**, **Component** | The equipment under control (device or software product) carrying a HEART; a subsystem or part of it | Section 5.1 |
| **Owner**, **Consumer**, **Peer** | Asset owner (operator); API client; peer system in machine-to-machine messaging | Section 5.1 |
| **Status** | Health state (`healthy`, `degraded`, `failing`, `unknown`) | Section 5.2; Part 3, Section 3.2 |
| **Capability**, **Action** | Device function exposed as an operation; a tracked command (job) with a life cycle | Section 5.3; Part 3, Section 3.6 |
| **Initiator** | Request originator (principal type), taken from the access token | Section 5.3; Part 6, Section 2 |
| **Risk** (`read`, `write`, `destructive`, `hazardous`), **physical** | Action criticality class; an action with a real-world effect (actuation) | Section 5.4; Part 6, Section 2.1 |
| **Privacy level**, **Clearance** | Data classification label; the highest classification a caller is authorised to receive | Section 5.5; Part 5 |
| **Fail closed** | Fail-secure (default deny) | Section 5.5 |
| **Scope** | OAuth 2.0 scope | Section 5.6; Part 4 |
| **Module** | Optional feature module (conformance option) | Section 5.6; Section 14.1 |
| **Conform** | Conformance to a claim, shown by passing its tests | Section 5.6; Section 14; Part 9 |
| **Playbook** | Rule set or runbook: an event-condition-action rule a person adopts | Section 5.3; Part 7, Section 4.3 |
| **Reflex** (tier) | Rule engine: compiled rules and thresholds | Part 7, Section 5 |
| **Recall** (tier) | Keyword and phrase lookup in an operation index | Part 7, Section 5 |
| **Intelligence tier** | No standard term; defined in Part 7, Section 5 | Part 7, Section 5 |
| **API Index**, **System Map**, **Resolver** | Operation index; the device's own operation catalogue; intent resolver | Part 7, Sections 4 and 5 |
| **Model Slot** | Model adapter interface | Part 7, Section 3 |
| **Consultation** | Diagnostic query to a model, holding computed features, not raw data | Part 7, Section 7.2 |
| **Proposal** | Candidate change from an untrusted proposer | Part 7, Section 7.3 |
| **Trial** | Supervised change with automatic rollback (NETCONF confirmed commit, RFC 6241) | Part 7, Section 7.5 |
| **Outcome** | The result record of a Trial | Part 7, Section 7.5 |
| **Feature Set** | Conformance class (Basic, Connected, Full) | Section 14.1; Part 3, Section 7 |
| **Core class** | Hardware resource class | Part 7, Section 8 |
| **Profile** | Device class profile, as the USB and Bluetooth device classes | Part 8 |
| **Signal table** | Point list (an I/O list or data dictionary) | Signal Tables |
| **Custom definition**, **native passthrough** | Vendor-specific command description; raw protocol passthrough | Part 8, Section 9 |
| **HEART Gateway** | Gateway (reverse proxy for many systems) | Part 4, Section 9 |
| **HEART Hub** | Remote monitoring service (device cloud) | HEART Hub 1.0 |
| **HEART Line** | A line-based serial protocol for small devices | Part 4, Section 12 |
| **Command Center** | Lease issuer and answer signer: the gateway to a model | Kill Switch 1.0, Section 1.2 |
| **Lease** | A permissive with a deadline, as in a dead-man's switch; a lease in the sense of Gray and Cheriton (1989) | Kill Switch 1.0, Section 1.2 |
| **Cut** | A trip | Kill Switch 1.0, Section 1.2 |
| **Lift** | A reset of one trip | Kill Switch 1.0, Section 1.2 |
| **Brainless** | Degraded mode with no model | Kill Switch 1.0, Section 1.2; Part 7, Section 7.8 |
| **Warden** | An independent safety monitor and power interlock | Kill Switch 1.0, Section 1.2; HEART Warden 1.0 |
| **Fire drill** | Proof test | Kill Switch 1.0, Section 1.2 |
| **Cut epoch** | Fencing token | Kill Switch 1.0, Section 1.2 |
| **Sannata** | Mass silencing: cutting many systems at once by misuse of the switch | Kill Switch 1.0, Section 7 |
| **Agent** | Autonomous software agent; an untrusted proposer acting in a loop | HEART Agents 1.1, Section 1.2 |
| **Agent instance**, **Lineage** | A process with a parent; a process tree and delegation chain | HEART Agents 1.1, Section 2 |
| **Agent lease** | A permissive with a deadline, as in a dead-man's switch, for one agent instance | HEART Agents 1.1, Section 2.4 |
| **Plan**, **Plan approval** | A workflow held as an object; transaction confirmation over a batch of steps | HEART Agents 1.1, Sections 3 and 5 |
| **Invariant** | Forbidden state combination; a cross-interlock | HEART Agents 1.1, Section 4.1 |
| **Cumulative limit** | Rate-of-change limit over a window | HEART Agents 1.1, Section 4.2 |
| **Runaway** | A tripped circuit breaker | HEART Agents 1.1, Section 9.2 |
| **Tool route** | Tool-calling interface: MCP, UTCP, OpenAPI-described tools, a provider's function calling | HEART Agents 1.1, Section 15.1 |
| **Tool definition digest**, **skill digest** | Pinned tool definition; pinned plug-in bundle (defence against a tool or skill changed after approval) | HEART Agents 1.1, Section 15.1 |
| **Payment mandate** | The terms an agent payment commits to (payee, amount, currency, limits, expiry), as an AP2 mandate | HEART Agents 1.1, Section 15.6 |
| **Input** (`inputs` in the Card) | Sensor input; external data source, with its declared kind, common-cause group and exposure | HEART AI Inputs 1.1, Sections 1.3 and 2.1 |
| **Input state** (`ok`, `doubtful`, `failed`) | Data quality flag, as OPC UA Good, Uncertain and Bad | HEART AI Inputs 1.1, Section 4.1 |
| **Input basis**, **confirmed basis** | The evidence an automatic action rests on; independent corroboration | HEART AI Inputs 1.1, Section 4.3 |
| **Voice principal** | Device service account for spoken requests (an AI agent registration) | HEART AI Inputs 1.1, Section 6.3 |
| **Motion policy** | Learned visuomotor policy; vision-language-action (VLA) model; robot foundation model | HEART Physical AI 1.1, Section 2.1 |
| **Skill Action** | Task-level command with bounds | HEART Physical AI 1.1, Section 2.2 |
| **Action chunk** | Short trajectory segment; receding-horizon setpoint sequence | HEART Physical AI 1.1, Section 3 |
| **Motion envelope** | Operating envelope for motion (workspace, speed, force, power, separation) | HEART Physical AI 1.1, Section 2.3 |
| **Safety limits** | Safety-rated limits; the safety configuration | HEART Physical AI 1.1, Section 2.4 |
| **Envelope guard** | Runtime assurance monitor; safety filter (ASTM F3269) | HEART Physical AI 1.1, Section 2.4 |
| **Fallback controller** | The simple controller of a Simplex architecture: the non-AI controller that gives the brainless service for motion | HEART Physical AI 1.1, Section 4 |
| **Dynamically stable machine** | Machine with actively controlled stability | HEART Physical AI 1.1, Section 1.2 |
| **Model artefact** | The deployed binary of a model (after quantisation, pruning or compilation); each has its own model fingerprint | HEART Physical AI 1.1, Section 6.1 |
| **Judgement** | Uncertainty estimate with an applicability (out-of-distribution) check | HEART AI Judgement and People 1.1, Section 2 |
| **Calibration statement** | Calibration report (reliability diagram data) | HEART AI Judgement and People 1.1, Section 2.5 |
| **Lowering** | Graceful degradation of authority | HEART AI Judgement and People 1.1, Section 2.3 |
| **Brief** | Pre-approval disclosure; transaction display | HEART AI Judgement and People 1.1, Section 4 |
| **Care status** | Protected-user designation | HEART AI Judgement and People 1.1, Section 6.1 |
| **Model fingerprint** (`modelDigest`) | Content-addressed identifier: SHA-256 over a model's weights and the runtime settings that shape its answers; a new fingerprint is a new model | HEART Model Lifecycle 1.1, Section 2 |
| **Factory model** | The model version a purpose had when the unit left the factory, or the newest the maker shipped since; never a learned state | HEART Model Lifecycle 1.1, Section 6.5 |
| **Learned state** | Weights or adapters changed by on-device learning; a new model version | HEART Model Lifecycle 1.1, Section 6.1 |
| **Learning envelope** | A change-control bound on learning: what it may change, from which data, how much and how often | HEART Model Lifecycle 1.1, Section 6.2 |
| **Drift** | A lasting change in a model's behaviour in the field, against its declared baseline (model monitoring) | HEART Model Lifecycle 1.1, Section 5 |
| **AIBOM** | AI bill of materials: a signed SPDX 3.0 or CycloneDX document saying what a model version is and where it came from | HEART Model Lifecycle 1.1, Section 7 |
| **Decommissioning record** | Sanitisation certificate: the signed record of what a system erased when it was taken out of service | HEART Model Lifecycle 1.1, Section 8.3 |
| **Clinical function** | Basic safety and essential performance (IEC 60601-1), therapy and the alarm system | HEART Medical Robots 1.1, Section 1.2 |
| **Clinical capability**, **clinical request** | A user-initiated device function, and a command to it | HEART Medical Robots 1.1, Sections 1.2 and 3.2 |
| **Patient phase** | Patient connected: a state of use in which a cut, a drill or a model change could change what the device does to a patient | HEART Medical Robots 1.1, Section 1.2 |
| **Medical minimal risk condition** | The safe state the risk analysis (ISO 14971) names for a phase | HEART Medical Robots 1.1, Section 6.1 |
| **LoA** | Level of autonomy of a medical robot (Yang et al., 2017); degree of autonomy (IEC TR 60601-4-1) | HEART Medical Robots 1.1, Section 4 |

---

## 6. How it fits together *(informative)*

```
     PEOPLE            OTHER SYSTEMS          AI MODELS (optional)
        │                    │                       ▲
        │                    │                       │ only what the
        ▼                    ▼                       │ Valve allows
  ┌──────────────────────────────────────────────────┴───┐
  │                     THE HEART API                    │ ◄ the one door
  ├──────────────────────────────────────────────────────┤
  │                                                      │
  │   KNOW                         CARE                  │
  │   Monitoring: live picture     Tending: notice,      │
  │   of parts, state, events      explain, fix, ask     │
  │                                                      │
  │   VALVE: decides what data may leave, keeps receipts │
  │   GATE:  decides which actions need a person's yes   │
  │                                                      │
  ├──────────────────────────────────────────────────────┤
  │      THE PRODUCT: its own program, sensors, motors   │
  │      (keeps running normally if the HEART stops)     │
  └──────────────────────────────────────────────────────┘
```

Everyone, the HEART's own AI included, goes through the same API (one door), so every check always applies. The **Valve** guards data going *out*; the **Gate** guards actions going *in*. The HEART sits on top of the product, never underneath it: if the HEART fails, the product carries on.

---

## 7. A day in the life *(informative)*

The worked example, one air conditioner with a short-cycling compressor taken through every Autonomy Level, is in [Part 2, Section 3](HEART-Part-2-Autonomy-Levels-1.0.md). Along the way it sends its Card and Pulses, records Rhythm events, raises an Arrhythmia, asks for approval, sends a summary through the Valve with a Receipt, and finally follows a Playbook.

---

## 8. Six things you can do with any system *(informative)*

Every interaction with any HEART system, from a sensor to a server, is one of six basic kinds. Engineers call these *primitives*: the basic building blocks.

| Primitive | The question | Example |
|---|---|---|
| **Discover** | What is here, and what can it do? | Read the Card |
| **Read** | What is this value? | Read the room temperature |
| **Write** | Please change this value. | Set the target temperature to 22 °C |
| **Invoke** | Please do this. | Recalibrate the sensor |
| **Observe** | Tell me when this changes. | Send me every new alert |
| **Transfer** | Move this file. | Download the error log, install an update |

These six are not new. Other device standards have used the same set for years: W3C Web of Things has properties, actions and events, and OMA LwM2M has Read, Write, Execute and Observe. HEART uses the familiar set on purpose.

---

## 9. When the standard does not know your command *(informative)*

No standard can list every command every product will ever need. A 3D printer, a lift and a coffee machine will always have commands nobody here predicted.

So HEART does not try to list them all. It gives every request a route, through a **ladder** of five steps. A request uses the first step that fits.

| Step | Use it when | Works the same on every product? |
|---|---|---|
| 1. **Standard operation** | Most products need it. For example, "read the Pulse". | Yes |
| 2. **Standard name** | The action is common, but each product does it differently. For example, `restart_component`. | Yes |
| 3. **Custom definition** | Only this product has it. For example, "purge nozzle 2". | It describes itself, so any tool can discover it and call it |
| 4. **Vendor path** | The product needs its own design. | No, but it is still secured |
| 5. **Native passthrough** | Nobody has described the command yet, so the device's own protocol is used directly. | No, and only a person may use it |

Each step down is less portable. That nudges common needs up into the standard over time.

---

## 10. The principles

Every rule in every part of HEART comes from one of these seven principles. When a rule is unclear, these decide.

| # | Principle | What it means in practice |
|---|---|---|
| 1 | **Awareness lives inside.** | The HEART is part of the product. Intelligence can be remote, but knowing and caring happen locally. |
| 2 | **One language for everything.** | A washing machine and a web app answer the same questions in the same format. |
| 3 | **Works without AI or internet.** | Noticing, explaining, alerting and stopping never depend on an AI model or a network. |
| 4 | **Models suggest, systems decide.** | Nothing an AI says is ever carried out directly. It passes the same checks as any other request. |
| 5 | **Private unless allowed.** | Unclassified data is treated as private. Unapproved actions do not run. Every transfer of private data leaves a receipt. |
| 6 | **The product and people come first.** | The HEART stays out of safety functions and control loops. If it fails, the product carries on normally. |
| 7 | **Build on what exists.** | HEART reuses well-known standards wherever one fits, and only defines something new where nothing exists. |

---

## 11. HEART and other standards *(informative)*

HEART is not built from scratch. It uses existing standards as building blocks and works beside others.

### 11.1 Standards HEART is built on

You do not need to know these to understand HEART. They matter to engineers, because existing tools for them already work with HEART.

| Standard | What it is | What HEART uses it for |
|---|---|---|
| **HTTP** | The protocol of the web | The main way to reach a HEART |
| **JSON** and **JSON Schema** | A common data format, and a way to describe its shape | Every message, and checking messages are correct |
| **CloudEvents** | A common wrapper for event messages (CNCF) | The outer wrapper of every HEART message |
| **OpenAPI** | A standard description of web APIs | The machine-readable HEART API |
| **OAuth 2.0** | The usual way apps get permission to act for someone | Logins and permissions |
| **MQTT** | A light messaging protocol for devices | Connecting small devices |
| **W3C Trace Context** | A way to follow one request across many systems | Tracing requests |
| **RFC 9457** | A standard format for error messages | HEART error messages |

### 11.2 Standards HEART works beside

These do related jobs. HEART does not replace any of them. A system can support them and HEART together, and its Card can point to them.

| Standard | What it does | How HEART relates |
|---|---|---|
| **OpenTelemetry** | Collects detailed metrics, logs and traces for engineers | HEART's Vitals are a short summary. Detailed data stays in OpenTelemetry. |
| **MCP** (Model Context Protocol) | Lets AI assistants use tools | A HEART's capabilities can be offered as MCP tools, and still pass HEART's approval gate. |
| **A2A** (Agent2Agent) | Lets AI agents hand tasks to each other | An AI agent can carry both an A2A card and a HEART Card. |
| **W3C Web of Things** | Describes what a device offers | HEART adds health, care and privacy on top. |
| **OMA LwM2M** | Manages small connected devices | Uses the same basic actions as HEART (Section 8). |
| **OPC UA** | Connects machines in factories | Planned: HEART's information (Part 3) carried inside OPC UA. |
| **Asset Administration Shell** | The Industry 4.0 standard for digital twins | Planned: HEART's information as one section ("submodel") of a factory digital twin. |
| **Matter** | Connects smart-home devices | Possible future connection type (Part 4). |

### 11.3 Ideas HEART borrows

| Source | Idea borrowed |
|---|---|
| **Autonomic computing** (IBM, 2001 onwards) | The loop *monitor → analyse → plan → act*, sharing what the system knows |
| **OBD-II** (cars) | One standard way to ask any product what is wrong, with shared fault codes |
| **SAE J3016** (driving automation levels) | Six numbered levels, each with an operational domain, which HEART calls an Area (Part 2) |
| **The USB and Bluetooth device classes** | Ready-made profiles for each kind of product (Part 8) |
| **The Wi-Fi and Bluetooth logos** | A test and certification mark buyers can trust (Part 9) |
| **Levels of automation** (Sheridan and Verplank, 1978) | Grading how much a machine decides and does without a person, in numbered levels (Part 2) |
| **Types and levels of automation** (Parasuraman, Sheridan and Wickens, 2000) | Separate levels for sensing, analysing, deciding and acting: the four jobs of Part 2, Section 2 |
| **Leases** (Gray and Cheriton, 1989) | A right that ends by itself unless renewed, so a lost holder cannot keep it: the brain lease and the control lease (Part 6; Command Center) |
| **Certificate Transparency** (RFC 6962, RFC 9162) | An append-only Merkle log that anyone can check, for cuts, lifts and keys (Command Center) |
| **TUF and Sigstore** | Releases signed by the maker's key and recorded in a public log before devices accept them (Command Center) |
| **The reference monitor** (Anderson, 1972) | One check that every request passes, which cannot be bypassed and is small enough to test: the approval gate, with "one door" for the Core (Part 6; Part 7, Section 2) |
| **The simplex architecture** (Sha, 2001) | A complex, untrusted part (the AI "brain") beside a simple, trusted one that keeps the product safe and takes over when the complex part is cut (Part 6, Section 6.2; Design Note 1) |
| **OPC UA StatusCode quality** | A value carries a quality of `good`, `uncertain` or `bad` (Part 3, Section 8, properties) |
| **ISA-18.2 and IEC 62682** (alarm management) | The alarm life cycle: raise, acknowledge, shelve, resolve (Arrhythmias and mutes, API Standard 5.1) |
| **Sparkplug birth and death** | A device announces itself on connect, and the broker announces its death for it (MQTT "last will" publishing a Pulse of `unknown`, Part 4, Section 11) |
| **NETCONF confirmed commit** (RFC 6241) | A change that rolls back by itself unless it is confirmed: Trials (Part 7, Section 7.5) |

---

## 12. Where to go next *(informative)*

| If you want to know | Read |
|---|---|
| How much a product does on its own | [Part 2: Autonomy Levels](HEART-Part-2-Autonomy-Levels-1.0.md) |
| How the whole standard is organised | [The HEART-CORTEX Standards Family](HEART-Standards-Family.md) |
| Which documents are normative | [Start Here](HEART-Start-Here.md), "The normative document set". The [API Standard](HEART-API-Standard-1.0.md) says, section by section, which of its sections are normative. |
| How to build one | The guides for an [air conditioner](../../guides/AC-Temperature-Controller.md) and a [photo app](../../guides/Photo-Editing-Software.md) |

---

## 13. Open items *(informative)*

| Item | Why it matters |
|---|---|
| **HEART terms in other languages** | Words like Arrhythmia and Pulse need agreed translations, or should stay in English everywhere, with the plain terms of Section 5.8. |
| **Mappings to OPC UA, the Asset Administration Shell and Matter** | Listed as planned in Section 11.2. Each needs work with the group that owns that standard. |
| **A shared fault-code list** | The OBD-II comparison only holds once Part 3 publishes standard alert codes that everyone uses. |

---

## 14. Conformance

1. **What applies.** The requirements that apply to a product are those of the normative documents ([Start Here](HEART-Start-Here.md), "The normative document set") for each piece it claims (Part 9, Section 2): its Feature Set and every Feature Set below it; each module it lists in `card.modules`; its Autonomy Level and every level below it (Part 2, Section 8); each profile it lists in `card.profiles` (Part 8); Part 5 always; and Part 7 if it claims a Core class.
2. **What conforms.** A product conforms to a claim when it meets every requirement (every "shall" and "shall not" clause) that applies, and passes every Part 9 test that applies with the result the test requires (Part 9, Sections 6 and 8). A failed `should` test does not stop conformance; it is listed under *Known gaps* in the Declaration (Part 9, Sections 7.1 and 8).
3. **How it is claimed.** The rules for a claim, and the minimum claim, are in Part 9, Section 2. A reading track is never a claim.

### 14.1 Feature Sets and modules

These rules keep the numbers of API Standard 2 and 2.1, whose sections point here. Part 3, Sections 7 and 8, explain them.

1. **HC 1.14.1(1)** *[Basic]* **Three Feature Sets.** A system shall state its Feature Set in `card.featureSet`, as `basic`, `connected` or `full` (test `P3-FEATURE-SET`). **HC 1.14.1(1)(a)** *[Basic]* A system shall meet every requirement of the Feature Set it states and of each Feature Set below it (test `P3-CARD`).

   | Feature Set | Adds | Who it suits |
   |---|---|---|
   | **HEART Basic** | Card (device description), Pulse (health report), Arrhythmias (alarms), minimum Tending (fault detection and escalation), Valve (data-egress filter) | Any product, including small devices |
   | **HEART Connected** | Rhythm (event log), Ask, Inbox, Subscriptions, Valve receipts (egress audit records), full Card | Most applications and services |
   | **HEART Full** | Capability invocation, Actions with approval, Evolution (model registry), reasoning in the Reason format | Systems that heal themselves or act on request |

   > *Note (informative).* Each Feature Set includes the ones below it. A Card that carries only `level` is read as if it said `featureSet` (Section 5.6). The word "level" in HEART means the Autonomy Level (Part 2), never the Feature Set.
2. **HC 1.14.1(2)** *[Basic]* **Tending in every Feature Set.** Every system that claims conformance, in any Feature Set, shall meet Autonomy Level A1, "Minimum Tending" (Part 2, HC 2.4(1) to HC 2.4(6); tests `P2-A1-1`, `P2-A1-2`, `P2-A1-3`, `P2-A1-4`).
   > *Note (informative).* A system that only reports its state is monitored, not tended, and has no claim to make.
3. **HC 1.14.1(3)** *[Basic]* **Above the Feature Set.** A system shall answer a request for an operation above the Feature Set it states, or for an operation of a module it does not list in `card.modules`, with HTTP status `501` and problem code `not-implemented` (test `P3-501`). Exception: the three Action operations of HC 1.14.1(4).
4. **HC 1.14.1(4)** *[Advanced; upgrades HC 1.14.1(1)]* **The Action operations follow the Actions.** A system that offers any operation that changes something (so can create an Action, Part 6, Section 2.4), in any Feature Set, shall also offer `GET /heart/v1/actions`, `GET /heart/v1/actions/{id}` and `POST /heart/v1/actions/{id}/decision` (no test yet).
   > *Note (informative).* Every Connected system offers such an operation, and so does a Basic system with a module that changes anything. A system that can create no Action answers the three with `501 not-implemented` (HC 1.14.1(3)).
5. **HC 1.14.1(5)** *[Advanced; upgrades HC 1.14.1(1)]* **Modules.** A system that lists a module in `card.modules` shall offer every operation of that module (API Standard 13) (test `P3-CARD`). Exception: an operation that the module's own rule in Part 3, Section 14 (API Standard 13.2), makes optional.
   > *Note (informative).* Everything beyond the Feature Sets is an optional module, listed in `card.modules`. The `agents` module, for AI agents that act through plans, with lineage and budgets, is defined in [HEART Agents 1.1](HEART-Agents-1.1.md).
6. **HC 1.14.1(6)** *[Advanced; upgrades HC 1.14.1(1)]* **Modules that go together.** A system whose `card.featureSet` is `full` shall list the `control` module in `card.modules` (test `P3-CARD`). **HC 1.14.1(6)(a)** *[Advanced; upgrades HC 1.14.1(1)]* A system that lists the `core` module in `card.modules` shall state `card.featureSet` `full` (test `P3-CARD`).
   > *Note (informative).* Any system able to act on its own has to be stoppable, so Full brings `control`. Serving plain-language requests creates Actions that need the approval operations of Full, so `core` needs Full.
