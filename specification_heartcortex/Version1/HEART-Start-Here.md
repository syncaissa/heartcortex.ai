# Start Here: Which HEART-CORTEX Track Are You On?

**The one entry page: what HEART is, what is normative, which documents your product needs, and your reading track**

> **Status:** HEART-CORTEX 1.0 Candidate. Informative: this document adds no requirements. The rules are in the normative documents listed below, in "The normative document set". A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

HEART-CORTEX 1.1 Candidate adds six documents to the 1.0 Candidate set: they are marked "1.1 Candidate" in "The normative document set". What 1.1 changes, and every behaviour that is stricter than 1.0, is in "[Changes from 1.0](#changes-from-10-informative)", below.

---

## In one minute

**HEART-CORTEX** is an open standard for products, devices and apps that watch their own health and, at higher levels, act on their own or use AI. **HEART** (Holistic Evolving AI for Reconnaissance & Tending) keeps a product healthy; **CORTEX** (Control and Oversight of Reasoning, Trust and EXecution) keeps people in control of its AI. Technical text says HEART for short.

In engineering terms: the product serves a self-description (Card), a health report (Pulse) and alarms with standard fault codes (Arrhythmias); every field has a privacy level that a filter (the Valve) enforces; and anything an AI or a rule proposes passes a reference-monitor gate that needs a present person for risky changes, with a stop control and a kill switch for the AI.

A product claims two things: a **Feature Set** (Basic, Connected or Full) and an **Autonomy Level** (A1 to A5; see HC 9.2(3)), such as "HEART Connected · A2". The [Standards Family](HEART-Standards-Family.md) maps the nine parts and explains the two scales.

You do not read all of it. Pick one of three **tracks**; each track page lists the exact sections, the Part 9 tests and the finish line.

| Track | For products that | Usual claim | Extra reading | Start |
|---|---|---|---|---|
| **Track 1** | Watch themselves and tell a person when something is wrong | `basic` · A1 | about 1 hour 45 minutes | [Track 1](HEART-Track-1.md), and [HEART Basic on one page](HEART-Basic-Profile-1.0.md) |
| **Track 2** | People log in to, change, update, approve and connect to other systems | `connected` · A1 or A2 | 1 hour 30 minutes to 2 hours more | [Track 2](HEART-Track-2.md) |
| **Track 3** | Act on their own, use an AI brain, run fleets, or are machines that move | `full` · A3 to A5 | 1 hour 20 minutes to about 4 hours more | [Track 3](HEART-Track-3.md) |

**Each track includes the one before it.** A Track 2 reader reads Track 1 first. The boundaries follow [Part 2](HEART-Part-2-Autonomy-Levels-1.0.md), Section 8: A2 needs Rhythm history, which is Connected; A3 needs the approval gate and the stop control, which are Full.

**A track is how you read, not what you claim.** Never write "HEART Track 2" on a box. A product claims a Feature Set and an Autonomy Level and proves them with the tests in [Part 9](HEART-Part-9-Testing-and-Certification-1.0.md). One exception to the reading order: a `basic` product with a module that changes things (`lifecycle`, writable `properties`) reads Track 2, because changes need logins and the rules for people.

---

## Find your track

Find the row closest to your product. If two rows fit, take the higher track.

| Your product | Examples | Track |
|---|---|---|
| Reports its own health; nothing outside can change it | A dog collar reporting battery and GNSS faults; a soil sensor; a smart plug that only reports | **1** |
| A microcontroller with only a serial port | An Arduino or ESP32 sensor, with a bridge on a nearby computer | **1** (HEART Line) |
| Watches a machine it must never control | A pump station PLC, a 3D printer, an EV charger, a pacemaker: the certified controller decides; a medical device also reads [HEART Medical Robots 1.1](HEART-Medical-Robots-1.1.md), Sections 1 to 3, 6 and 8 | **1** |
| Only reports to HEART Hub | A device watched at `heartcortex.ai/device/<id>` | **1** |
| Its owner logs in to see private values or history | A home gateway, an appliance app, a server streaming history to a dashboard | **2** |
| A person changes it through HEART, or approves from afar | A new setpoint, a restart, a firmware update, an approval on HEART Hub | **2** |
| It explains **why** a fault happened, with evidence (A2) | "The filter is blocked, high confidence" | **2** |
| Many systems behind one address, or on a broker | A HEART Gateway, MQTT sensors, webhooks | **2** |
| It **suggests** a fix and waits for a yes (A3), or fixes known problems by adopted rules (A4) | A thermostat proposing a cheaper schedule; a shop server restarting a stuck worker | **3**, Stop 3A |
| It uses an **AI model** to plan or propose, or fixes new problems (A5) | A greenhouse controller asking a model for a watering plan | **3**, Stop 3B |
| One command goes to **many systems**, or it is a **machine that moves** | A fleet rollout; robots, excavators, drones, ships, rovers, spacecraft | **3**, Stop 3C, and its [Part 8](HEART-Part-8-Product-Fit-1.0.md) profile if there is one; also [HEART Physical AI 1.1](HEART-Physical-AI-1.1.md) if an AI model drives the motion (a humanoid, a robot arm with a vision-language-action model) |
| A **medical robot** that acts on a patient | A surgical, rehabilitation or assistive robot | **3**, Stop 3C, and [HEART Medical Robots 1.1](HEART-Medical-Robots-1.1.md) |

An AI that only explains alerts stays in Track 2. Anyone logging in, or talking through a Gateway, webhooks or MQTT, means at least Track 2. If a rule, another system or an AI starts any change, even one a person then approves, it is Track 3.

---

## Which documents you need

| You are | Documents |
|---|---|
| Building any HEART (Track 1) | Parts 1, 2, 3, 4, 5 and 9; Part 6, Section 9 (stay out of safety functions); [HEART Basic on one page](HEART-Basic-Profile-1.0.md) as the summary; HEART Hub if you report to it |
| Building a Connected product (Track 2) | Track 1's, plus Part 6, Sections 2, 3 and 10; the API Standard sections for the modules you offer; Signal Tables if you serve many signals |
| Building a Full product (Track 3) | Track 2's, plus all of Part 6; Part 7 (HEART Core) if you embed it; HEART Kill Switch 1.0 with Command Center and Warden if an AI model works at A3 or above; Part 8 for a machine with a profile; HEART AI Inputs 1.1 if the product's AI reads cameras, microphones, positioning or radio, or takes spoken requests; HEART Model Lifecycle 1.1 if the product has an AI model |
| Writing a tool that talks to HEARTs | Parts 1, 3, 4 and 5 |
| A buyer or product manager | Part 1 and Part 2, "In one minute"; Part 9, Sections 2 and 8.1; for a machine, Part 8 |
| Responsible for privacy or compliance | Parts 5 and 6 (Section 10); HEART Hub, Section 8; the [Regulatory Crosswalk](HEART-Regulatory-Crosswalk-1.0.md); HEART Model Lifecycle 1.1, Sections 7 and 8, if the product has an AI model |
| Testing or certifying a product | Part 9, the track page that matches the claim, and the Regulatory Crosswalk |

---

## The normative document set

HEART-CORTEX 1.0 Candidate is these documents, and HEART-CORTEX 1.1 Candidate adds the six marked "1.1 Candidate". A requirement lives in exactly one of them; where another document repeats it, it points there, and the repeat is informative.

| Document | Role |
|---|---|
| [Part 1 Basics](HEART-Part-1-Basics-1.0.md) | Normative (terms, conformance) |
| [Part 2 Autonomy Levels](HEART-Part-2-Autonomy-Levels-1.0.md) | Normative |
| [Part 3 Information Model](HEART-Part-3-Information-Model-1.0.md) | Normative |
| [Part 4 Connections](HEART-Part-4-Connections-1.0.md) | Normative |
| [Part 5 Privacy (the Valve)](HEART-Part-5-Privacy-1.0.md) | Normative. Its normative text is API Standard Section 4, with its section numbers kept |
| [Part 6 Human Control and Safety](HEART-Part-6-Human-Control-and-Safety-1.0.md) | Normative |
| [Part 7 HEART Core](HEART-Core-Standard-1.0.md) | Normative. The file `HEART-Core-Standard-1.0.md` is Part 7 |
| [Part 8 Product Fit](HEART-Part-8-Product-Fit-1.0.md), with [Signal Tables](HEART-Signal-Tables-1.0.md) | Normative |
| [Part 9 Testing and Certification](HEART-Part-9-Testing-and-Certification-1.0.md) | Normative |
| [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md) | Normative |
| [Command Center 1.0](HEART-Command-Center-1.0.md), [Warden 1.0](HEART-Warden-1.0.md) | Normative annexes to HEART Kill Switch 1.0 (protocol and hardware detail) |
| [HEART Hub (Monitor) 1.0](HEART-Monitor-1.0.md) | Normative for its protocol sections; site operation informative |
| [API Standard 1.0](HEART-API-Standard-1.0.md) | Normative only for the sections its section-status table marks normative; the rest informative, kept for numbering |
| [HEART Agents 1.1](HEART-Agents-1.1.md) | Normative (1.1 Candidate), except sections marked informative: plans, lineage, plan approval, budgets and the record for AI agents that act in many steps |
| [HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md) | Normative (1.1 Candidate), except sections marked informative: input provenance, instructions in the physical world, sensor spoofing, synthetic voices and voice interfaces |
| [HEART Physical AI 1.1](HEART-Physical-AI-1.1.md) | Normative (1.1 Candidate), except sections marked informative: motion policies, action chunks, takeover, robots near people, AI on small chips, and the `manipulator` profile of Part 8 |
| [HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md) | Normative for products that claim it (1.1 Candidate), except Sections 8 to 11: confidence and out-of-domain, grounded explanations, the brief before approval, no persuasion, children, supported decisions and accessible approval |
| [HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md) | Normative (1.1 Candidate), except sections marked informative: model updates, drift, learning, the AI bill of materials, end of life |
| [HEART Medical Robots and AI Medical Devices 1.1](HEART-Medical-Robots-1.1.md) | Normative (1.1 Candidate), except sections marked informative; with the `medical` and `medical-robot` profiles of Part 8 |
| [Safety Case](HEART-Kill-Switch-Safety-Case-1.0.md), [Traceability](KILL-SWITCH-TRACEABILITY.md), [Kill switch in one page](HEART-Kill-Switch-In-One-Page.md), [Security Rules Explained](HEART-Security-Rules-Explained-1.0.md), [Design Note 1](HEART-Design-Note-1-Brain-and-Heart.md), [HEART Basic on one page](HEART-Basic-Profile-1.0.md), this page, the track pages, [Standards Family](HEART-Standards-Family.md), [README](README.md) | Informative |
| [Regulatory Crosswalk](HEART-Regulatory-Crosswalk-1.0.md) | Informative |

There is no "the Part prevails" rule. When a requirement appears in two places, exactly one is normative and the other points to it; a difference between them is a defect to report.

---

## Changes from 1.0 *(informative)*

This section lists what HEART-CORTEX 1.1 changes from the published 1.0. It adds no requirements; each item names the clause that holds the rule. The full list of rules, each marked 1.0 or 1.1, is [HC-RULES.md](HC-RULES.md).

### Versions, paths and schemas

- **One base path.** Every 1.x system serves the API under `/heart/v1`. The minor version is in the `Heart-Version` response header: a 1.0 system sends `1.0`, and a system that offers any operation, field or behaviour introduced in 1.1 sends `1.1` (Part 4, HC 4.4.1(1)(a)).
- **Clients check the version.** A client that relies on a 1.1 behaviour (such as `physicalAI.deadlineMs`, an input's `source`, `judgement` or `claims`, or the tool-route rules) checks that the response's `Heart-Version` minor is at least 1, and does not use an answer that lacks it (Part 4, HC 4.4.1(3), HC 4.4.1(3)(a); test `P4-VERSION-CLIENT`).
- **No per-operation fallback.** There is no 1.0 form and 1.1 form of the same operation. An operation a system does not offer answers `501 not-implemented` (Part 1, HC 1.14.1(3)); clients find out what a system offers from its Card and its `Heart-Version`.
- **Schemas.** The 1.1 schemas are in [`schemas/1.1/`](schemas/1.1/), with `$id`s under `https://heartcortex.ai/schemas/1.1/`. The published 1.0 schemas stay in [`schemas/1.0/`](schemas/1.0/), byte for byte as released, and never change. The 1.1 documents, OpenAPI file, examples and tools use `schemas/1.1/`. Ten schemas are new in 1.1: `agent`, `agent-definition`, `agent-plan`, `approval-brief`, `calibration-statement`, `decommission`, `drift`, `learning`, `motion-chunk` and `motion-envelope`.
- **Rule numbers.** Every requirement now has one permanent HC number, `HC <document>.<section>(<n>)`, such as HC 6.2.3(5), with a tier (Basic or Advanced) and the tests that check it ([HC-RULES.md](HC-RULES.md), from `rules/hc-register.json`). The old IDs (such as `API-7.4.13`, `KSR-20`, Part 3 rule 24.4) stay valid as aliases, and the old-ID table in HC-RULES.md maps them. Requirements use ISO wording: shall, shall not, should, should not, may.

### What 1.1 adds

- **Six documents** (1.1 Candidate): [HEART Agents 1.1](HEART-Agents-1.1.md), [HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md), [HEART Physical AI 1.1](HEART-Physical-AI-1.1.md), [HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md), [HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md) and [HEART Medical Robots and AI Medical Devices 1.1](HEART-Medical-Robots-1.1.md). Part 8 gains the profiles `manipulator`, `medical` and `medical-robot`.
- **Tool routes and MCP** (HEART Agents 1.1, Section 15): one gate for every tool route (MCP, UTCP, OpenAPI tools, function calling), pinned tool definitions and skills, no token passthrough, sandboxing of code an agent runs, and agent payments. Test group `P6-TOOL` (Part 9, Section 6.16).
- **New operations** (183 to 204 in the OpenAPI file; none removed, and no existing operation changed its risk or scope):
  - Agents: `POST`/`GET /heart/v1/agents`, `GET /agents/{id}`, `GET /agents/definitions`, `PUT`/`DELETE /agents/definitions/{name}`, `POST /agents/{id}/plans`, `GET /agents/plans/{planId}`, `POST /agents/plans/{planId}/cancel`, `POST /agents/{id}/stop`.
  - Evolution: `GET /evolution/aibom/{modelDigest}`, `GET /evolution/drift`, `POST /evolution/drift/clear`, `DELETE /evolution/drift/{id}`, `GET`/`PUT /evolution/learning`, `POST /evolution/learning/review`, `POST /evolution/restore`.
  - Motion: `GET /motion/envelopes`, `PUT`/`DELETE /motion/envelopes/{id}`.
  - New error codes: `agent-ended`, `invariant-failed`, `lineage-exceeded`, `plan-required`.
- **New fault codes** (73 to 84): `H-07011 ai.agent-runaway`, `H-07012 ai.agent-budget-exceeded`, `H-07013 ai.answer-late`, `H-07014 ai.miscalibrated`, `H-07015 ai.model-unverified`, `H-07016 ai.out-of-domain`, `H-07017 ai.oversight-weak`, `H-08009 sensors.implausible`, `H-08010 sensors.spoofing-suspected`, `H-09007 actuators.unexpected-contact`, `H-11008 security.synthetic-media-suspected`.
- **New events** in Part 3, Section 5.8, among them `ai.tool.call`, `ai.tool.changed`, `ai.agent.skill-changed`, `ai.agent.skill-vetted`, `ai.agent.payment` and `tending.oversight.summary`.

### Stricter than 1.0

A product that met the 1.0 text can fail these in 1.1.

| Area | What changed | Clause |
|---|---|---|
| Approval gate | A human envelope's `maxPerDay` and `cooldownSec` count the changes of all people together, not only one person's | HC 6.2.3(23) |
| AI and kill switch | While the brain is cut, its lease has lapsed or it has none, or Stop is on, every non-`read` `ai` request is refused with `409 autonomy-stopped`: every tool call, every `invoke` and every other operation. Only a request that lowers risk passes. In 1.0 such a request could go through the gate and wait for a person (`202`) | HC 16.15.2(5) |
| AI and kill switch | During a Command Center move, a lease is accepted only under the new lease key that the move named; the old key's lease is refused and counted as an error | HC 14.7.4(45)(l) |
| AI and tool routes | Any system that offers its capabilities as tools, or whose AI uses outside tools, passes every tool call through the `invoke` gate; pins tool definitions and refuses a changed one until a person approves it; passes no token through; never treats an elicitation answer as presence; uses TLS on remote tool routes; records every call as `ai.tool.call`; gives tool output to a model only as untrusted context; and treats every payment as `destructive`, with its own approval. In 1.0 only the MCP gate rule applied | HC 16.15.2(1), HC 16.15.2(6), HC 16.15.3(1), HC 16.15.3(2), HC 16.15.3(4), HC 16.15.4(2), HC 16.15.5(1), HC 16.15.6(1) |
| Alerts | When a silence or mute ends and the alert is still not fixed, the alert reaches the owner's route within the time to notice, counted from the end of the silence | HC 2.4(5)(c) |
| Alerts | An alert held back while offline is delivered exactly once, within the time to notice after the network returns | HC 2.4(6)(b) |
| Connections | With a pinned Gateway key, a request whose `heart` signature does not verify gets `401`. That covers a signature set dated more than 5 s ahead, one signed for another target URI, or an algorithm not named. 1.0 named only the stale case | HC 4.9.4(1)(a) |
| Connections | Renew, handover, release and reclaim need an `Idempotency-Key` like every other non-read `POST`. The 1.0 exemption (Part 3 rule 24.4) is gone | HC 4.4.3(3) |
| Connections | A Gateway sends `Access-Control-Allow-Origin` only for origins on the owner's list, and answers a CORS preflight with `204` and the stated methods and headers | HC 4.9.3(6) |
| Connections | A Gateway refuses another principal's join of a bound ID with `409`, and a message sent as that system by another principal with `403` | HC 4.9.3(1) |
| Connections | A request body nested more than 100 levels deep (objects and arrays together) is refused with `400 invalid-request` | HC 14.5.6(2) |
| Privacy | Valve receipts also cover non-public data sent to webhook subscribers | HC 5.4.5(4) |
| Privacy | `llmCeiling: private` without a granted `model-provider` consent is refused with `409 conflict` | HC 5.4.4(3) |
| Privacy | A Card or Valve policy classification that raises a field its parent's schema requires above the parent's level is refused with `400 invalid-request`, and a system configured with one does not start | HC 5.4.3(4)(a) |
| HEART Hub | Approval requests and owner requests, with their decisions and results, are deleted when they lapse: an approval request at its `expiresAt`, at most 7 days; an owner request 10 minutes after confirmation. Decisions are re-sent only while their requests have not lapsed | HC 13.8(3), HC 13.7.1(6) |
| HEART Hub | No plain MQTT to the broker on the local network: TLS unless the traffic never leaves one machine | HC 4.7.1(1), HC 13.5(3) |
| Command Center | The system ID is checked (`400 invalid-request`) before the signature, and a restore that carries a system ID is refused | HC 11.3(10)(c) |
| Profiles | A user-assigned `card.brain.region` that no claimed profile defines, other than `ZZ`, makes the system refuse to start | HC 8.3(2)(k) |
| Autonomy | The current level is exact: 4 for every `limitedBy` other than `stopped`, 2 after a failed drill, otherwise 5 | HC 2.7(4) |
| Certification | The Declaration is at a URL readable without signing in; "Known gaps" lists every requirement known not to be met; nothing is claimed while an applicable critical or must test has not run; the test sheet is filled in and dated before the first run | HC 9.7.3(1), HC 9.7.1(7), HC 9.8(1), HC 9.5.1(1) |
| Versions | A system that offers anything introduced in 1.1 sends `Heart-Version: 1.1`; a client that relies on 1.1 checks it | HC 4.4.1(1)(a), HC 4.4.1(3), HC 4.4.1(3)(a) |

### Required by 1.0, now stated as a clause and tested

1.0 already required these, but its text was spread out or implicit, and early implementations (including the reference code) did not all follow it. In 1.1 each one is a numbered clause with a test. Check your product against them.

| What | Clause |
|---|---|
| A product whose AI model works at A3 or above has a Command Center (Part 2 rule 7 and API 7.4 rule 2 in 1.0) | HC 2.5(20), HC 2.5(20)(a), HC 2.5(21) |
| The device button is a way for a person to confirm their own request only. It never approves an AI proposal: approving one needs proof of presence over the digest (`403 presence-required`). On a medical robot the button may arm, never fire | HC 6.3.6(2)(d), HC 21.5(2)(a) |
| A voice or `/serve` request that writes needs the person's confirmation at every level, A5 included. An allowlist entry, a Playbook or the level is not that confirmation | HC 7.6.2(3)(a) |
| Firing an Action and `/serve` need an `Idempotency-Key`; keys are kept 24 hours | HC 4.4.3(3), HC 4.4.3(5) |
| Every alert that is not fixed is escalated, of any severity, with `status: escalated`. A silence ends within 30 days | HC 2.4(5), HC 2.4(5)(a), HC 2.4(5)(b) |
| Connected writes to `arrhythmias` and `subscriptions` pass the gate; `PATCH /subscriptions/{id}` is `write` | HC 6.2.4(2), HC 14.5.1(2) |
| Deleting a custom definition fails its waiting Actions | HC 8.9.5(2) |
| A proof of presence over another digest gets `403 presence-invalid` | HC 6.3.6(2)(a) |
| Every lease, cut and Lift reaches the Warden first | HC 14.7.4(51)(a) |
| A handover, and Stop, end an `autonomy` lease | HC 3.14(68), HC 3.14(68)(a), HC 3.14(69) |

> *Note (informative).* **Inputs and autonomy.** A product that claims HEART AI Inputs 1.1 should cap at A3 what its AI does on doubtful inputs (HC 17.4.2(3)). This is a recommendation of a new document, so it does not bind a product that claims only 1.0.

### Looser than 1.0

- An alert a person has silenced or muted is not escalated while the silence lasts (the Exception in HC 2.4(5)).
- A token with missing claims gets least access instead of being refused (HC 4.6.1(1)).
- Region `ZZ` is exempt from HC 8.3(2)(k).
- `413`, `416`, `502` and `504` follow HTTP (HC 14.5.6(1)).
- For the new 1.1 documents only: motion chunks relayed through the Core (Exception in HC 6.9(2)), alternative pins approved in advance (Exception in HC 6.4.1(1)), and the AI Inputs Exception in HC 2.7(4).

---

## How to read a track page

Every track page has the same seven parts: who it is for; what you will build; what to read, in order, with times; what you can skip; templates and simulators; the Part 9 tests that apply, with weights; and the finish line. Times assume about 150 words a minute.

## Disclaimer

Although care has been taken to make this standard, its reference implementation, templates, proofs and results accurate, they are provided "as is", without warranty of any kind, express or implied, including fitness for a particular purpose. Products, environments, hardware, models and conditions of use vary widely, and the tests and proofs cover only the models, configurations and conditions they state. Anyone who uses HEART-CORTEX, in whole or in part, is solely responsible for testing it thoroughly for their own product, environment and applicable regulations, and for the safety of what they build. Liability for any use lies solely with the user; the author and Syncaissa Systems Inc. accept no liability for any loss, damage or injury arising from it.
