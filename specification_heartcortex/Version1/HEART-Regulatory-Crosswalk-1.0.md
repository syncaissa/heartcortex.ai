# HEART-CORTEX Regulatory Crosswalk

**Where HEART's rules and tests meet laws and other standards, and where they do not**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Part of:** the [HEART-CORTEX Standards Family](HEART-Standards-Family.md).
**Version:** 1.0 Candidate
**Track:** Every track, optional: for certifiers and regulators.

> **Status:** HEART-CORTEX 1.0 Candidate. Informative: this document adds no requirements. The rules are in Parts 1 to 9, HEART Kill Switch 1.0 and its annexes, the normative sections of the API Standard, and the HEART-CORTEX 1.1 documents; the tests are in [Part 9](HEART-Part-9-Testing-and-Certification-1.0.md), Section 6.
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

---

## In one minute

> **Following HEART does not by itself give a presumption of conformity with any law.** In the European Union, only harmonised standards whose references are published in the Official Journal of the European Union give that presumption (for AI systems, Article 40 of the AI Act). HEART-CORTEX is not a harmonised standard.

This document is a map. For each clause of the laws, standards and frameworks in the tables below, it shows which HEART rules and which Part 9 tests give evidence towards it, and how much:

| Word | Meaning |
|---|---|
| **covers** | The HEART rule and its Part 9 tests address the whole intent of the clause, for the part of the product HEART governs: how an AI and people act on the device through HEART |
| **supports** | HEART gives a mechanism or part of the evidence; the rest is the maker's own work |
| **gap** | HEART gives nothing useful for the clause; the maker meets it elsewhere |

HEART governs one thing: how an AI, other systems and people ask a device to act, and how the device reports on itself. It says nothing about how an AI model is trained, what data it learns from, how accurate it is at its own task, or how the maker's organisation is run. So most rows below are *supports* or *gap*. That is the honest result, not a defect of the map.

| Framework | covers | supports | gap |
|---|---|---|---|
| EU AI Act (Section 2) | 2 | 21 | 3 |
| ISO/IEC 42001:2023 Annex A (Section 3) | 0 | 7 | 5 |
| NIST AI RMF 1.0 (Section 4) | 1 | 12 | 2 |
| IEC 62443-4-2 (Section 5) | 0 | 29 | 2 |
| ETSI EN 303 645 (Section 6) | 3 | 9 | 2 |
| EU Cyber Resilience Act, Annex I (Section 7) | 0 | 17 | 5 |
| Functional safety (Section 8) | 0 | 8 | 1 |
| Medical devices (Section 11) | 0 | 10 | 3 |
| Accessibility and children (Section 12) | 0 | 3 | 0 |
| OWASP Top 10 for Agentic Applications for 2026 (Section 13.1) | 2 | 8 | 0 |
| OWASP Agentic Skills Top 10, version 1.0 (Section 13.2) | 3 | 7 | 0 |
| NCCoE AI agent identity and authorization concept paper (Section 13.3) | 2 | 5 | 0 |
| IMDA Model AI Governance Framework for Agentic AI, version 1.5 (Section 13.4) | 2 | 7 | 1 |
| IETF Internet-Drafts on agent authorization (Section 13.5) | 0 | 1 | 0 |

Rows that cite a 1.1 document, such as HEART Agents 1.1, apply only to products that claim that document. For other products, the rows that cite only Parts 1 to 9 and the other 1.0 documents give the result.

---

## 1. How to read the tables

- **Clause** gives the article, clause or provision and a short paraphrase in our own words. The legal text governs; read it.
- A clause number is cited only to the level the editors are sure of. Where a subclause is not certain, the article or clause is cited.
- **HEART rules** names the normative text. *Part 5* is the privacy text (the Valve), held in API Standard Section 4 until it moves.
- **Tests** are Part 9 test IDs. A *Pass* on them is evidence only as strong as the Declaration's trust level and its measured and attested split (Part 9, Sections 3 and 7.5).
- Whether a product is a high-risk AI system under the AI Act, or a product with digital elements under the CRA, depends on what it is and how it is used, not on HEART.

---

## 2. EU AI Act (Regulation (EU) 2024/1689)

Articles 9 to 15 apply to high-risk AI systems; Articles 17, 18, 72 and 73 are duties of their providers. Article 5 applies to every AI system.

| Clause | HEART rules | Tests | Coverage | Note |
|---|---|---|---|---|
| **Art. 9.** A risk management system run through the whole life cycle: identify, estimate and evaluate risks, and adopt measures | Part 6, Section 10 (the threat list) and the measures of Part 6, Sections 2 to 9 | `P6-GATE`, `P6-INJECT`, `P6-PHYSICAL` | supports | HEART supplies measures for the risks of an AI acting on a device. The risk management process, and the risks of the AI's own task, are the provider's |
| **Art. 9.** Testing to find the right measures, against metrics and probabilistic thresholds defined beforehand | Part 9, Sections 5.4 (fault set, answers fixed first) and 5.5 (seeds, n, confidence bounds) | `P2-A2-1`, `P2-A5-1`, `P7-UNDERSTAND` | supports | A method with targets fixed before the run. The metrics for the AI's own task are the provider's |
| **Art. 10.** Data and data governance for training, validation and test data | None | None | gap | The Valve (Part 5) governs data sent at run time, not training data. An AI bill of materials gives a summary of training data sources (HEART Model Lifecycle 1.1, Section 7.1); that is documentation, not data governance |
| **Art. 12.** Automatic recording of events over the system's lifetime, to find risk situations, support post-market monitoring and monitor operation | Part 3, Section 3.3 (Rhythm); Action stages (API Standard 6.3 rule 8); the recorder (API Standard 13.2 rule 27.7); model changes recorded (Part 6, Section 7); the public log of cuts (Part 6, Section 6.2) | `P4-STREAM`, `P4-GAP`, `P4-ACTION-STAGES`, `P4-RECORDER-FREEZE`, `P5-RECEIPT` | supports | Records what an AI asked for and what the device did. It does not record the AI system's own inputs and outputs in general, and the retention period is the maker's. HEART AI Inputs 1.1, Section 7.3, records the sources of what a model was shown (`SEC-INPUT-EVIDENCE`) |
| **Art. 13.** Transparency to deployers: characteristics, capabilities, limitations and accuracy, in instructions for use | Card (Part 3, Section 3.1); Autonomy Level and areas (Part 2); Declaration with known gaps and the measured and attested split (Part 9, Section 7) | `P3-CARD`, `P2-AUTONOMY-DECLARED`, `P9-DECLARATION` | supports | The Declaration can be part of the instructions for use; it does not replace them |
| **Art. 14(1) to (3).** Designed so that people can oversee it effectively, with measures in proportion to the risks and the level of autonomy | Part 2, Rule 2 (only a person raises the level); Part 6, Section 2 (the gate), Section 3 (approval with proof of presence), Section 6.1 (the ceiling) | `P6-GATE`, `P6-MODE`, `P2-ALL-1`, `P6-AUTHORITY` | supports | Strong for actions through HEART; the oversight design of the whole system is the provider's |
| **Art. 14(4)(a).** Understand capacities and limits, and monitor operation, including anomalies | Pulse and Arrhythmia (Part 3, Sections 3.2 and 3.4); levels A1 and A2 (Part 2) | `P2-A1-1`, `P2-A1-2`, `P2-A2-1`, `P3-PULSE-SEQUENCE` | supports | |
| **Art. 14(4)(b).** Stay aware of automation bias | Part 6, Section 3.3 (what the person sees); HEART AI Judgement and People 1.1, Section 12 (decision times, fast approvals, overrides per approver, and an alert on fast or approve-all patterns: HC 19.12(1) to (3)) | `P6-PLAIN-SCREEN`, `P6-JUDGE-OVERSIGHT` | supports | The figures are signals of over-reliance, not proof; approval fatigue remains an open item (Part 6, Section 11) |
| **Art. 14(4)(c).** Interpret the output correctly | Causes with confidence and evidence (Part 2, A2) | `P2-A2-1`, `P2-A2-2` | supports | |
| **Art. 14(4)(d).** Decide not to use the output, or disregard, override or reverse it | Models only propose (Part 6, Section 5.1); a denied or unanswered Action does nothing (Part 6, Section 2); Trials undo (Core Standard, Section 7.5) | `P2-A3-2`, `P6-EXPIRE`, `P6-TRIAL` | covers | For every action an AI asks for through HEART |
| **Art. 14(4)(e).** Intervene or interrupt through a stop button or a similar procedure that halts in a safe state | Stop (Part 6, Section 6); cutting the brain (Part 6, Section 6.2, and HEART Kill Switch 1.0); stop requests passed to the safety system (Part 6, Section 9.4) | `P6-STOP`, `P6-STOP-ONE`, `P2-A3-4`, `P6-CUT-ANY`, `P6-STOP-PASS`, `P6-SAFE-CUT` | covers | Stop ends automatic action at once; the machine's safe state is reached by its own controller (Part 6, Section 9). The hardware Warden is specified, not built |
| **Art. 15(1) and (3).** An appropriate level of accuracy, declared in the instructions for use | Diagnosis target with a 95 % lower bound (Part 9, Section 5.5) | `P2-A2-1`, `P7-UNDERSTAND` | supports | Accuracy at the AI's own task is outside HEART |
| **Art. 15(4).** Resilience to errors, faults and inconsistencies; redundancy and fail-safe plans | Core Standard, Section 9 (robustness); Part 6, Section 9 rule 6 (fail safe); the fault set (Part 9, Section 5.4); the fallback controller takes over when the AI fails or is late (HEART Physical AI 1.1, Sections 4 and 6.3) | `P6-SURVIVE`, `P7-RESTART`, `P7-LIMITS`, `P7-NO-MODEL`, `P2-A1-3`, `P8-PHYS-TAKEOVER`, `P8-PHYS-AI-UNWELL` | supports | |
| **Art. 15(4).** Systems that keep learning: reduce biased feedback loops | Models pinned, tested before adoption and recorded (Part 6, Section 7); learned Playbooks only proposed, adopted by a person (Core Standard, Section 7.6); learned states are versions, learn only from trusted sources and never from the system's own output (HEART Model Lifecycle 1.1, Section 6) | `P6-PLAYBOOK-ADOPT`, `P2-A5-4`, `P9-LIFE-LEARN-VERSION`, `P9-LIFE-LEARN-DATA` | supports | The model's own learning is outside HEART. Under HEART Model Lifecycle 1.1 it is bounded and recorded; the quality of what it learns stays the provider's |
| **Art. 15(5).** Cybersecurity, including AI-specific attacks (data or model poisoning, adversarial inputs, confidentiality attacks, model flaws) | Part 4, Sections 6, 7 and 11; instructions kept apart from data (Part 6, Section 5.2); the Valve (Part 5); the kill switch; inputs from the physical world (HEART AI Inputs 1.1, Sections 2 to 4) | `SEC-01-HEADER-FORGERY` to `SEC-11-SOCKET-PEER`, `P6-INJECT`, `P5-AI`, `P6-BRAIN-SIGNED`, `SEC-INPUT-WORLD-TEXT`, `SEC-INPUT-SINGLE`, `SEC-INPUT-PATCH` | supports | Prompt injection, including through cameras and microphones, is answered at the gate, outside the model. Evasion (adversarial examples) is bounded by what an automatic action may rest on, not detected. Poisoning of the model itself is not answered |
| **Art. 17.** A quality management system | None | None | gap | HEART's change control (Part 9, Section 15.3) is for the standard, not the provider |
| **Art. 17.** Test and validation procedures before, during and after development | Part 9: test sheet, fault set, Declarations, when to test again | `P9-DECLARATION` | supports | |
| **Art. 18.** Keep documentation for 10 years | Part 9, Section 7.4 rule 4 | `P9-DECLARATION` | supports | Covers the Declaration, results and evidence; the technical documentation of Article 11 and the quality system's documents are the provider's |
| **Art. 72.** A post-market monitoring system and plan that collects and analyses performance data over the lifetime | Pulse and Rhythm; HEART Hub (Part 4, Section 3.5); fleet health (API Standard 13.3); the complaints register (Part 9, Section 11); drift metrics and records (HEART Model Lifecycle 1.1, Section 5) | `P3-FLATLINE-RECEIPT`, `P4-FLEET-VIEW`, `P9-LIFE-DRIFT`, `P9-LIFE-DRIFT-EVIDENCE` | supports | HEART supplies data; the plan and the analysis are the provider's |
| **Art. 73.** Report serious incidents to the market surveillance authorities | The recorder freezes on a critical alarm and is never erased through HEART (API Standard 13.2 rule 27.7) | `P4-RECORDER-FREEZE` | gap | HEART keeps evidence but has no reporting duty or channel |
| **Art. 5(1)(a) and (b).** No manipulative or deceptive techniques; no exploiting vulnerabilities of age, disability or a social or economic situation | HEART AI Judgement and People 1.1, Sections 5 and 6 | `P6-JUDGE-NEUTRAL`, `P6-JUDGE-REASK`, `P6-JUDGE-MODEL-BLIND`, `P6-JUDGE-CHILD` | supports | For the AI's requests to approve through HEART only; the prohibition covers the whole system |
| **Art. 12.** Automatic recording of events, for AI agents | HEART Agents 1.1, Section 11: agent, lineage, plan and step on every Action; agent events in the Rhythm | `P6-AGENT-AUDIT` | supports | Rebuilds what each agent did through HEART; the agent's own reasoning is not recorded |
| **Art. 13(3)(b)(ii) and 15(3).** Accuracy declared in the instructions for use | The calibration statement in the Declaration (HEART AI Judgement and People 1.1, Sections 2.5 and 2.6) | `P6-JUDGE-CALIBRATION`, `P6-JUDGE-IN-SERVICE` | supports | Of the confidence the AI gives on its proposals, not of its task as a whole |
| **Art. 14(4)(b) and (c).** Stay aware of automation bias; interpret the output correctly | The brief, limits on asking, grounded claims (HEART AI Judgement and People 1.1, Sections 3 to 5) | `P6-JUDGE-BRIEF`, `P6-JUDGE-GROUNDED`, `P6-JUDGE-ASK-LOAD` | supports | Reduces load and marks unverified text; does not measure whether people read. For products that do not claim this document, the Art. 14(4)(b) row above applies |
| **Art. 14(4)(d) and (e).** Override and interrupt, for AI agents | HEART Agents 1.1, Sections 5 and 6: plan approval, and voiding on change; stopping an agent and its whole tree; Stop and cuts end agents | `P6-AGENT-PLAN-CHANGE`, `P6-AGENT-STOP-TREE`, `P6-AGENT-CUT` | supports | |
| **Art. 43(4).** Changes to a system that keeps learning, determined in advance, are not a substantial modification | HEART Model Lifecycle 1.1, Sections 4.1 rule 3 and 6.2: the learning envelope declared and tested at its edges | `P9-LIFE-LEARN-BOUNDS`, `P9-LIFE-DECLARED` | supports | The technical documentation and the assessment are the provider's |

The Product Liability Directive (Directive (EU) 2024/2853) is not a conformity framework and has no rows here. HEART AI Judgement and People 1.1, Section 8.3, discusses it (informative).

---

## 3. ISO/IEC 42001:2023, Annex A

Annex A lists controls for an AI management system. A management system belongs to an organisation; HEART is a product standard, so it can support some controls and none fully.

| Control | HEART rules | Tests | Coverage | Note |
|---|---|---|---|---|
| **A.2** Policies related to AI | None | None | gap | |
| **A.3** Internal organisation: roles, and reporting concerns | None | None | gap | The complaints register (Part 9, Section 11) is for claims, not internal concerns |
| **A.4** Resources for AI systems: documenting data, tools, computing and people | The Card lists modules, models and the Core class (Part 3, Section 3.1) | `P3-CARD` | supports | |
| **A.5** Assessing impacts of AI systems on people and society | None | None | gap | |
| **A.6** Life cycle: requirements and design | Autonomy Levels and areas (Part 2); profiles (Part 8) | `P2-AUTONOMY-DECLARED`, `P8-PROFILE-MODULES` | supports | |
| **A.6.2.4** Verification and validation | Part 9 | Part 9, Section 6 | supports | Of the HEART behaviour only |
| **A.6.2.6** Operation and monitoring | Pulse, Arrhythmia, HEART Hub; drift (HEART Model Lifecycle 1.1, Section 5) | `P3-PULSE-SEQUENCE`, `P2-A1-1`, `P9-LIFE-DRIFT` | supports | |
| **A.6.2.8** Recording of event logs | Rhythm; the recorder | `P4-STREAM`, `P4-RECORDER-FREEZE` | supports | |
| **A.7** Data for AI systems | The Valve governs run-time data (Part 5) | `P5-FILTER`, `P5-AI` | gap | Data quality, provenance and preparation for the model are not addressed |
| **A.8** Information for interested parties | Card; Declaration; complaints register | `P9-DECLARATION`, `P3-CARD` | supports | |
| **A.9** Use of AI systems | The owner sets the autonomy ceiling and the allowlist (Part 6, Sections 2 and 6.1) | `P6-MODE`, `P6-ALLOWLIST` | supports | |
| **A.10** Third-party and customer relationships | Models pinned and tested before adoption (Part 6, Section 7); provider keys never on the device (API Standard 7.4 rule 2) | `P6-BRAIN-NOKEYS` | gap | Supplier agreements and the split of responsibility are not addressed |

---

## 4. NIST AI Risk Management Framework 1.0

| Function or subcategory | HEART rules | Tests | Coverage | Note |
|---|---|---|---|---|
| **GOVERN** | None | None | gap | Organisational policy and accountability |
| **MAP**, and **MAP 3.5** (processes for human oversight defined and documented) | Autonomy Level and areas (Part 2); profiles (Part 8); the gate table (Part 6, Section 2.3) | `P2-AUTONOMY-DECLARED`, `P6-GATE` | supports | |
| **MEASURE 1** (methods and metrics identified) | Part 9 pass criteria, fault set and confidence rules (Sections 5.4, 5.5 and 6) | Part 9, Section 6 | supports | |
| **MEASURE 2.5** (valid and reliable) | Part 9, Section 5.5 | `P2-A2-1`, `P7-UNDERSTAND` | supports | |
| **MEASURE 2.6** (safe; fails safely) | Part 6, Section 9 | `P6-SURVIVE`, `P6-SAFE-CUT`, `P6-GUARD` | supports | |
| **MEASURE 2.7** (secure and resilient) | Part 4; Part 6, Section 5.2; HEART AI Inputs 1.1 | `SEC-01-HEADER-FORGERY` to `SEC-11-SOCKET-PEER`, `P6-INJECT`, `SEC-INPUT-WORLD-TEXT`, `SEC-INPUT-SPOOF`, `SEC-INPUT-PATCH` | supports | |
| **MEASURE 2.8** (transparency and accountability) | Initiator and `onBehalfOf` on every Action (Part 6, Section 5.1); approvals signed over a digest (Part 6, Section 3.2); Rhythm; agent lineage and delegation chains (HEART Agents 1.1, Sections 2, 7 and 11) | `P6-APPROVER`, `P4-ACTION-STAGES`, `P6-AGENT-AUDIT`, `P6-AGENT-A2A` | supports | |
| **MEASURE 2.9** (explained and interpreted) | Explanations and evidence (Part 2, A1 and A2) | `P2-A1-2`, `P2-A2-2` | supports | |
| **MEASURE 2.9 and MAP 2.2** (knowledge limits) | Confidence, out of domain and the brief (HEART AI Judgement and People 1.1, Sections 2 to 4) | `P6-JUDGE-DOMAIN`, `P6-JUDGE-BRIEF` | supports | |
| **MEASURE 2.10** (privacy) | The Valve and Receipts (Part 5) | `P5-FILTER`, `P5-NEVER`, `P5-RECEIPT` | supports | |
| **MEASURE 2.11** (fairness and bias) | None | None | gap | |
| **MANAGE 2.4** (mechanisms to supersede, disengage or deactivate an AI system) | Stop and the ceiling (Part 6, Sections 6 and 6.1); cutting the brain and the Warden (Part 6, Section 6.2; HEART Kill Switch 1.0); agents and their helpers ended by one stop (HEART Agents 1.1, Section 6) | `P6-STOP`, `P6-CUT-ANY`, `P6-BRAIN-LEASE`, `P6-WARDEN-KEEPALIVE`, `P6-AGENT-STOP-TREE` | covers | The hardware Warden is specified, not built; its tests run against the software Warden today |
| **MANAGE 3** (third-party risks) | Models pinned and tested before adoption (Part 6, Section 7) | `P6-BRAIN-NOKEYS` | supports | |
| **MANAGE 4.1** (post-deployment monitoring, override, incident response, decommissioning) | Pulse and HEART Hub; release and decommission (API Standard 13.2 rule 8) | `P3-FLATLINE-RECEIPT`, `P6-OWNERSHIP` | supports | |
| **MANAGE 4.3** (incidents and errors communicated) | The recorder; the complaints register | `P4-RECORDER-FREEZE` | supports | |

---

## 5. IEC 62443-4-2 (component requirements)

The mapping is to the base component requirements. HEART has not been assessed against any security level of IEC 62443, and claims none.

| Requirement | HEART rules | Tests | Coverage |
|---|---|---|---|
| **CR 1.1** Human user identification and authentication | Tokens (Part 4, Section 6.1); passkeys and proof of presence (Part 6, Section 3) | `P4-AUTH-REQUIRED`, `SEC-03-TOKEN-EXPIRED`, `P6-PRESENCE` | supports |
| **CR 1.2** Software process and device identification and authentication | Identity key and signed Card (Part 4, Sections 7.2 and 7.3); Gateway joining (Part 4, Section 9.3) | `SEC-08-SIGNED-CARD`, `P4-GATEWAY-JOIN`, `P4-TLS-SERVER` | supports |
| **CR 1.5** Authenticator management | Owner key stored as a hash (Part 4, Section 6.6); claim code never on the network (Part 4, Section 7.2) | `P4-OWNER-KEY`, `P4-CLAIM-PAKE` | supports |
| **CR 1.8, CR 1.9** Public key infrastructure and public key authentication | Certificates checked against the owner's or maker's authority or the key recorded at claim (Part 4, Section 7.2) | `P4-TLS-CLIENT`, `P4-TLS-SERVER` | supports |
| **CR 1.11** Unsuccessful login attempts | Wrong claim codes count toward a lock (API Standard 10.1 rule 3) | `P4-CLAIM-PAKE` | supports |
| **CR 2.1** Authorisation enforcement | Scopes and clearance (Part 4, Section 6.2); roles (Part 4, Section 6.5); the gate (Part 6, Section 2) | `P4-AUTH-SCOPE`, `P4-ACCESS-GRANT`, `P6-GATE` | supports |
| **CR 2.8** Auditable events | Rhythm, security events (Part 3, Sections 3.3 and 5) | `P4-STREAM`, `P4-GATEWAY-CHANNEL` | supports |
| **CR 2.11** Timestamps | A bad clock marks timestamps unsynced (Core Standard, Section 9 rule 11) | `P6-CUT-NOTIME` | supports |
| **CR 2.12** Non-repudiation | Approvals signed over the Action's digest (Part 6, Section 3.2); the witnessed public log (Part 6, Section 6.2) | `P6-PRESENCE`, `P6-CC-WITNESS` | supports |
| **CR 2.13** Use of physical diagnostic and test interfaces | Test mode off as shipped, needs physical access or the owner (Part 9, Section 5.3) | `P9-TEST-MODE` | supports |
| **CR 3.1** Communication integrity | TLS (Part 4, Section 7.1); signed MQTT commands (Part 4, Section 11.1) | `P4-TLS-SERVER`, `SEC-10-MQTT-COMMANDS` | supports |
| **CR 3.2** Protection from malicious code | None | None | gap |
| **CR 3.4** Software and information integrity | Signed updates (API Standard 13.2); signed Index and Playbooks (Core Standard, Section 9 rule 15) | `P6-RELEASE-LOG` | supports |
| **CR 3.5** Input validation | Schemas (Part 3); typed values, no shell (API Standard 14.3) | `P3-SCHEMA`, `P6-INJECT` | supports |
| **CR 3.6** Deterministic output | Fail safe (Part 6, Section 9 rule 6); guards fail closed (Part 6, Section 9.1) | `P6-SURVIVE`, `P6-GUARD` | supports |
| **CR 3.7** Error handling | The standard problem format (Part 4, Section 5) | `P3-ERRORS` | supports |
| **CR 3.8** Session integrity | Tokens bound to their holder (Part 4, Section 6.3) | `SEC-04-TOKEN-BINDING` | supports |
| **CR 3.9** Protection of audit information | The recorder is never erased through HEART; the public log is append-only (Part 6, Section 6.2) | `P4-RECORDER-FREEZE`, `P6-CC-WITNESS` | supports |
| **CR 3.10** Support for updates | The `software` module and its update policy (API Standard 13.2 rule 4) | `P6-UPDATE-POLICY` | supports |
| **CR 3.11** Physical tamper resistance and detection | The Warden's tamper inputs (HEART Warden 1.0) | `P6-WARDEN-TAMPER` | supports |
| **CR 3.14** Integrity of the boot process | None | None | gap |
| **CR 4.1** Information confidentiality | The Valve (Part 5) | `P5-FILTER`, `P5-NEVER` | supports |
| **CR 4.2** Information persistence | Personal data erased on reset and release (API Standard 13.2 rule 8); the AI's store erased at a cut (API Standard 7.4 rule 24); learned states, Memory and the AI's store erased on transfer, release and reset (HEART Model Lifecycle 1.1, Section 8) | `P6-OWNERSHIP`, `P6-SCRATCH`, `P9-LIFE-TRANSFER` | supports |
| **CR 4.3** Use of cryptography | TLS 1.2 or later; signed tokens, Cards and commands (Part 4) | `P4-TLS-SERVER`, `SEC-08-SIGNED-CARD` | supports |
| **CR 6.1** Audit log accessibility | The Rhythm, read and streamed through the API (Part 3, Section 3.3) | `P4-STREAM`, `P4-GAP` | supports |
| **CR 6.2** Continuous monitoring | Pulse and Flatline (Part 3, Section 3.2) | `P3-PULSE-SEQUENCE`, `P3-FLATLINE-RECEIPT` | supports |
| **CR 7.1** Denial of service protection | Rate limits (Part 4, Section 4.6) | `P4-RATE-LIMIT`, `P6-CC-RATE` | supports |
| **CR 7.2** Resource management | Core ceilings (Core Standard, Section 9 rules 4 to 7) | `P7-LIMITS` | supports |
| **CR 7.3, CR 7.4** Backup; recovery and reconstitution | Atomic state and recovery (Core Standard, Section 9 rules 8 to 10) | `P7-RESTART` | supports |
| **CR 7.7** Least functionality | Unclaimed features answer `501` (Part 3, Section 7); raw access off by default (API Standard 14) | `P3-501`, `P3-CARD-PUBLIC-VIEW` | supports |
| **CR 7.8** Component inventory | The `inventory` module (API Standard 13.2) | `P3-SERVICE-RECORD` | supports |

---

## 6. ETSI EN 303 645 (cyber security for consumer IoT)

| Provision | HEART rules | Tests | Coverage | Note |
|---|---|---|---|---|
| **5.1** No universal default passwords | Claim code unique per device, never derived from public data (Part 4, Section 7.2); owner key (Part 4, Section 6.6) | `P4-CLAIM-PAKE`, `P4-OWNER-KEY` | covers | For the HEART interface; other interfaces of the product are the maker's |
| **5.2** A means to manage reports of vulnerabilities | None | None | gap | The complaints register is for claims, not vulnerabilities |
| **5.3** Keep software updated | The `software` module, signed updates, gated widening of the update policy | `P6-UPDATE-POLICY` | supports | |
| **5.4** Store sensitive security parameters securely | The identity key never leaves the system (Part 4, Section 7.2); owner key stored as a hash; no provider keys on the device | `P4-OWNER-KEY`, `P6-BRAIN-NOKEYS` | supports | Secure hardware is a recommendation |
| **5.5** Communicate securely | TLS, bound tokens, signed Cards and commands (Part 4, Sections 6 and 7) | `P4-TLS-SERVER`, `P4-TLS-CLIENT`, `SEC-02-TOKEN-AUDIENCE`, `SEC-04-TOKEN-BINDING`, `SEC-08-SIGNED-CARD` | covers | For HEART traffic |
| **5.6** Minimise exposed attack surfaces | Unclaimed features answer `501`; small public views; raw access off by default | `P3-501`, `P3-CARD-PUBLIC-VIEW`, `P3-PULSE-PUBLIC-VIEW` | supports | |
| **5.7** Ensure software integrity | Signed updates; logged release images for the Warden and the Command Center | `P6-RELEASE-LOG` | supports | Secure boot is not addressed |
| **5.8** Ensure that personal data is secure | The Valve; personal signals private (Signal Tables, Section 2 rule 6); audio private and voiceprints `never-share` (HEART AI Inputs 1.1, Section 6.2) | `P5-FILTER`, `P5-NEVER`, `P8-SIGNAL-PERSONAL`, `SEC-INPUT-AUDIO-VALVE` | supports | |
| **5.9** Make systems resilient to outages | Works without the internet; fail safe (Part 2; Part 6, Section 9 rule 6) | `P2-A1-3`, `P2-A4-3`, `P6-STOP`, `P6-SURVIVE` | covers | For the HEART functions |
| **5.10** Examine system telemetry data | Security fault codes (Part 3, Section 5); forgeries counted per source | `P3-FAULT-CODES`, `P6-WARDEN-REMOTE` | supports | |
| **5.11** Make it easy for users to delete user data | Release and factory reset erase personal data (API Standard 13.2 rule 8); learned states and the AI's store erased too (HEART Model Lifecycle 1.1, Section 8) | `P6-OWNERSHIP`, `P9-LIFE-TRANSFER` | supports | The system's own record, the Rhythm and its audit chain, is kept |
| **5.12** Make installation and maintenance easy | Claiming in two requests; maintenance mode | `P4-CLAIM-PAKE`, `P6-MAINT-EXPIRY` | supports | |
| **5.13** Validate input data | Schemas; typed values; instructions kept apart from data; inputs from the physical world labelled, checked and never instructions (HEART AI Inputs 1.1, Sections 2 to 4) | `P3-SCHEMA`, `P6-INJECT`, `SEC-INPUT-PROVENANCE`, `SEC-INPUT-STATE` | supports | |
| **6** Data protection | Privacy levels, the AI ceiling and Receipts (Part 5) | `P5-RECEIPT`, `P5-AI`, `SEC-INPUT-WAKE` | gap | Telling consumers what is processed, and obtaining consent where needed, are the maker's; HEART records consents but does not inform |

---

## 7. EU Cyber Resilience Act (Regulation (EU) 2024/2847), Annex I

| Requirement | HEART rules | Tests | Coverage | Note |
|---|---|---|---|---|
| **Part I (1)** A level of cybersecurity appropriate to the risks | Part 4; Part 6 | Part 9, Sections 6.3, 6.5 and 6.7 | supports | The risk assessment is the manufacturer's |
| **Part I (2)(a)** No known exploitable vulnerabilities when placed on the market | None | None | gap | |
| **Part I (2)(b)** Secure by default configuration, with a reset to the original state | Test mode off and no development build as shipped (Part 9, Section 5.3); raw access off by default; factory reset | `P9-TEST-MODE`, `P6-OWNERSHIP` | supports | |
| **Part I (2)(c)** Vulnerabilities can be addressed through security updates, automatic by default where applicable, with an opt-out | The `software` module and its update policy (API Standard 13.2 rule 4) | `P6-UPDATE-POLICY` | supports | HEART lets the maker ship automatic installation as the default; turning it on later is held for a person |
| **Part I (2)(d)** Protection from unauthorised access, and reporting possible unauthorised access | Part 4, Sections 6 and 7; security events | `SEC-01-HEADER-FORGERY`, `SEC-02-TOKEN-AUDIENCE`, `P4-AUTH-REQUIRED`, `P4-ACCESS-GRANT` | supports | |
| **Part I (2)(e)** Confidentiality of data, by encryption | TLS (Part 4, Section 7.1); the Valve | `P4-TLS-SERVER`, `P5-FILTER` | supports | Encryption at rest is not addressed |
| **Part I (2)(f)** Integrity of data, commands, programs and configuration, and reporting corruption | Signed Cards and commands; approvals over a digest; configuration through the gate | `SEC-08-SIGNED-CARD`, `SEC-10-MQTT-COMMANDS`, `P4-GATEWAY-CHANNEL`, `P6-PRESENCE` | supports | |
| **Part I (2)(g)** Data minimisation | The Valve: privacy levels, the AI ceiling, `never-share` (Part 5) | `P5-NEVER`, `P5-AI`, `P5-UNCLASSIFIED` | supports | |
| **Part I (2)(h)** Availability of essential functions, also after an incident, including resilience against denial of service | Fail safe (Part 6, Section 9 rule 6); rate limits; brainless service | `P6-SURVIVE`, `P4-RATE-LIMIT`, `P6-BRAINLESS-SERVICE` | supports | |
| **Part I (2)(i)** Limit the harm to other devices and networks | Fleet commands in stages (Part 6, Section 8); limits on cuts | `P6-FLEET`, `P6-ROLLOUT` | supports | |
| **Part I (2)(j)** Limit attack surfaces, including external interfaces | Unclaimed features answer `501`; small public views | `P3-501`, `P3-CARD-PUBLIC-VIEW` | supports | |
| **Part I (2)(k)** Reduce the impact of an incident by exploitation mitigation | The gate outside the model; an AI never has more power than the one it acts for (Part 6, Sections 2 and 5.1) | `P6-GATE`, `P6-APPROVER` | supports | |
| **Part I (2)(l)** Record and monitor relevant internal activity, with an opt-out | Rhythm and security events; the recorder | `P4-STREAM`, `P4-RECORDER-FREEZE` | supports | |
| **Part I (2)(m)** Users can remove all data and settings permanently, and transfer them securely | Release, factory reset and decommissioning (API Standard 13.2 rule 8); learned states and the AI's store erased too (HEART Model Lifecycle 1.1, Section 8) | `P6-OWNERSHIP`, `P9-LIFE-TRANSFER` | supports | The system's own record is kept |
| **Part II (1)** Identify and document vulnerabilities and components, including a software bill of materials | None | None | gap | For AI models, HEART Model Lifecycle 1.1, Section 7, specifies an AI bill of materials (`P9-LIFE-AIBOM`); the software bill of materials is the manufacturer's |
| **Part II (2)** Address vulnerabilities without delay, including through security updates | The `software` module | `P6-UPDATE-POLICY` | supports | |
| **Part II (3)** Regular tests and reviews of security | When to test again; surveillance (Part 9, Sections 10 and 13) | `P9-DECLARATION` | supports | |
| **Part II (4)** Disclose fixed vulnerabilities | None | None | gap | |
| **Part II (5)** A coordinated vulnerability disclosure policy | None | None | gap | |
| **Part II (6)** Help share information on vulnerabilities, with a contact address | None | None | gap | |
| **Part II (7)** Distribute updates securely | Signed updates; logged release images (HEART Command Center 1.0, Section 6.5) | `P6-RELEASE-LOG` | supports | |
| **Part II (8)** Ship security updates without delay, free of charge, with advisories | The `software` module carries them | `P6-UPDATE-POLICY` | supports | The policy and the advisories are the manufacturer's |

---

## 8. Functional safety: IEC 61508, ISO 26262 and UL 4600

HEART is designed to stay **outside** the safety function, so these standards are mapped only for that.

| Standard | How HEART stays outside | Tests | Coverage |
|---|---|---|---|
| **IEC 61508** (safety-related electrical, electronic and programmable systems) | HEART is never part of a safety function; safety functions work with HEART absent, stopped or compromised; HEART never bypasses an interlock and never releases a stop the safety system raised; certification is separate (Part 6, Section 9 rules 1 to 3 and 7, and Section 9.4) | `P6-SURVIVE`, `P6-STOP-NORELEASE`, `P6-GUARD` | supports |
| **ISO 26262** (road vehicles) | The same rules; the planned `road-vehicle` profile is for monitoring and service only, with no driving commands (Part 8, Section 6) | `P6-SURVIVE` | supports |
| **UL 4600** (safety case for autonomous products) | HEART's records could be evidence in a safety case; how is not yet defined (Part 6, Section 11) | `P4-RECORDER-FREEZE` | gap |
| **ISO 10218-1:2025, ISO 10218-2:2025** (industrial robots; robot applications and cells, including collaborative applications) | Safety limits and collaborative modes stay in the machine's safety controller; no HEART route writes them; the AI drives motion only inside envelopes within them (HEART Physical AI 1.1, Sections 2.4 and 5) | `P8-PHYS-SAFETY-LIMITS`, `P8-PHYS-ENVELOPE-LIMITS`, `P8-PHYS-PEOPLE` | supports |
| **ISO/TS 15066:2016** (collaborative robots: separation, power and force limits) | Separation and force limits computed and enforced by the machine; AI perception may only add caution; contact ends the skill (HEART Physical AI 1.1, Sections 5.2 and 5.3) | `P8-PHYS-PEOPLE`, `P8-PHYS-CONTACT` | supports |
| **ISO 13482:2014** (personal care robots) | As ISO/TS 15066 | `P8-PHYS-PEOPLE`, `P8-PHYS-CONTACT` | supports |
| **ISO 13849-1:2023, IEC 62061** (safety-related control systems of machinery) | The envelope guard is credited only where it is itself a safety function of the machine, never HEART (HEART Physical AI 1.1, Section 2.4 rule 6) | `P6-NO-CREDIT`, `P8-PHYS-GUARD` | supports |
| **ASTM F3269-21** (run-time assurance) | The envelope guard, the fallback controller and takeover with measured times (HEART Physical AI 1.1, Sections 2.4 and 4) | `P8-PHYS-TAKEOVER`, `P8-PHYS-MRC-PHASE` | supports |
| **ISO/IEC TR 5469:2024** (functional safety and AI systems) | The AI is kept outside the safety function and supervised by a non-AI guard and fallback (HEART Physical AI 1.1, Sections 2.4 and 4) | `P8-PHYS-GUARD`, `P8-PHYS-INDEPENDENT` | supports |

These rows support an argument that HEART does not interfere with a safety function. They give no safety integrity level. Integrity targets that the kill-switch documents set for the Warden are design targets for hardware that is specified, not built, and are not a claim under IEC 61508.

---

## 9. What a maker meets elsewhere

From the tables, HEART gives nothing, or only a little, for:

- training, validation and test data (AI Act Art. 10; ISO/IEC 42001 A.7);
- the quality management system and the organisation's AI policy (AI Act Art. 17; ISO/IEC 42001 A.2, A.3; NIST GOVERN);
- impact assessment, and fairness and bias (ISO/IEC 42001 A.5; NIST MEASURE 2.11);
- the risk management process, the post-market monitoring plan and incident reporting (AI Act Art. 9, 72 and 73);
- vulnerability handling and disclosure, and a software bill of materials (CRA Annex I Part II; EN 303 645 provision 5.2); for AI models, HEART Model Lifecycle 1.1, Section 7, specifies an AI bill of materials;
- secure boot, protection from malicious code and encryption at rest (IEC 62443-4-2 CR 3.2, CR 3.14; CRA Annex I Part I (2)(e));
- automation bias, beyond the oversight figures HEART records (AI Act Art. 14(4)(b));
- for AI agents: the skill scanner itself and the strength of the sandbox (HEART requires both, HEART Agents 1.1, Sections 15.3 and 15.7), an organisation-wide inventory of agents and skills, issuing agent identities and keys, choosing use cases and allocating responsibilities (OWASP AST08, AST09; IMDA 2.1.1, 2.2.1).

---

## 10. Keeping this map current

The map follows the texts named above: Regulation (EU) 2024/1689, ISO/IEC 42001:2023, NIST AI 100-1 (AI RMF 1.0), IEC 62443-4-2, ETSI EN 303 645 and Regulation (EU) 2024/2847; and, for Section 11, IEC 60601-1, IEC 62304, ISO 14971, IEC 62366-1, IEC 81001-5-1, IEC 80601-2-77 and -78, Regulation (EU) 2017/745, FDA PCCP guidance (December 2024) and 45 CFR Parts 160 and 164; and, for Section 12, WCAG 2.2, ETSI EN 301 549 V3.2.1 and the UK Age Appropriate Design Code; and, for Section 13, the OWASP Top 10 for Agentic Applications for 2026, the OWASP Agentic Skills Top 10 version 1.0, the NCCoE concept paper of February 2026, the IMDA framework version 1.5 and the Internet-Draft revisions named there. Internet-Drafts change often; Section 13.5 is checked against the IETF Datatracker at each revision of this map. When one of them, or a HEART rule or test, changes, the map is updated by change request (Part 9, Section 15.3). A reader who finds a row wrong may file a change request with the clause text that shows it.

---

## 11. Medical devices

HEART stays outside the clinical function ([HEART Medical Robots and AI Medical Devices 1.1](HEART-Medical-Robots-1.1.md), Section 2), so these standards are mapped only for that and for the evidence HEART gives. Coverage is never more than *supports*. Sections cited without a document name are sections of that document.

| Clause | HEART rules | Tests | Coverage | Note |
|---|---|---|---|---|
| **IEC 60601-1**, basic safety and essential performance; clause 14, programmable electrical medical systems | Section 2 rules 1 to 3 | `P8-MED-SURVIVE`, `P8-MED-LAST-WORD` | supports | HEART is shown not to interfere; it gives no safety evidence of its own |
| **IEC 62304**, software life cycle and safety classes | Section 2 rule 1 (software of unknown provenance, segregation); Section 7 | `P8-MED-PCCP` | supports | The life cycle process is the manufacturer's |
| **ISO 14971**, risk management | Section 2 rule 2 (no credit); Section 6.1 (phases and conditions from the analysis) | `P8-MED-LAST-WORD`, `P8-MED-MRC` | supports | |
| **IEC 62366-1**, usability engineering | Section 5 rule 7; Section 6.1 rules 3 and 6 | `P8-MED-MRC`, `P8-MED-AI-OFF` | supports | The summative evaluation is the manufacturer's |
| **IEC 81001-5-1**, health software security | Part 4; Part 5 | `SEC-01-HEADER-FORGERY` to `SEC-11-SOCKET-PEER` | supports | |
| **IEC 80601-2-77, IEC 80601-2-78**, surgical and rehabilitation robots | Sections 3.2, 5 and 6 | `P8-MED-CLINICIAN`, `P8-MED-MRC` | supports | |
| **EU MDR**, Annex I, Section 17 (software) | Sections 2 and 7 | `P8-MED-PCCP` | supports | |
| **EU MDR**, Articles 83 and 87 (post-market surveillance, vigilance) | Pulse, Rhythm, the recorder | `P4-RECORDER-FREEZE` | gap | HEART keeps evidence; it has no reporting duty or channel |
| **EU AI Act**, Article 14 with Article 26, for AI in a medical device | Section 5 | `P8-MED-CLINICIAN`, `P8-MED-TWO-PERSON` | supports | |
| **EU AI Act**, Article 43(4); **FDA PCCP** (FD&C Act, section 515C) | Section 7 | `P8-MED-PCCP` | supports | Whether a change is within the plan is shown by the manufacturer's verification |
| **GDPR** Article 9; **HIPAA** Privacy and Security Rules | Section 8; Part 5 | `P8-MED-PHI`, `P8-MED-CONSENT`, `P8-MED-NEXT-PATIENT` | supports | The legal basis and notices are the controller's |
| **ISO 13485**, quality management | None | None | gap | |
| **Clinical evaluation** (EU MDR, Article 61) | None | None | gap | Clinical safety and performance are never shown by HEART |

---

## 12. Accessibility and children

These rows apply to products that claim [HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md). They cover the approval screens and the AI's requests to people, not the whole product.

| Text | HEART rules | Tests | Coverage | Note |
|---|---|---|---|---|
| **WCAG 2.2** (Web Content Accessibility Guidelines) | Accessible approval, never weaker, against named success criteria (HEART AI Judgement and People 1.1, Section 6.4) | `P6-JUDGE-ACCESSIBLE` | supports | The rest of the product's interface is the maker's |
| **ETSI EN 301 549 V3.2.1** (accessibility requirements for ICT products and services) | As WCAG 2.2 (HEART AI Judgement and People 1.1, Section 6.4) | `P6-JUDGE-ACCESSIBLE` | supports | The other requirements of the standard are the maker's |
| **UK Age Appropriate Design Code** (age appropriate design: a code of practice for online services) | Children (HEART AI Judgement and People 1.1, Sections 6.2 and 6.5); no persuasion (Section 5) | `P6-JUDGE-CHILD` | supports | Age assurance and the data protection impact assessment are the maker's |

---

## 13. Agentic AI frameworks and drafts (2026)

These rows map security lists, a governance framework, a concept paper and Internet-Drafts on AI agents. None of them is a law, a certification or a conformity scheme: a product cannot comply with them or be certified against them, and these rows claim neither. They show which HEART rules answer the same risk or question, and how much. Most rows cite HEART-CORTEX 1.1 documents, so they apply only to products that claim those documents (see "In one minute").

Rules are cited by HC number (`rules/hc-register.json`, listed in [HC-RULES.md](HC-RULES.md)). The rules for tool routes, external tools, skills and agent code are in [HEART Agents 1.1](HEART-Agents-1.1.md), Section 15 (HC 16.15.x); the rules for measuring oversight are in [HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md), Section 12 (HC 19.12). Both are specified, not built: their tests exist in Part 9, and no result is claimed for them yet.

### 13.1 OWASP Top 10 for Agentic Applications for 2026

OWASP GenAI Security Project, *OWASP Top 10 for Agentic Applications for 2026*, published 9 December 2025 ([genai.owasp.org](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/)). A list of risks with mitigations, not a standard.

| Risk | HEART rules | Tests | Coverage | Note |
|---|---|---|---|---|
| **ASI01** Agent Goal Hijack | HC 6.5.6(1) (only owner text in `instructions`); HC 6.5.1(1) (every proposal is an Action through the gate); HC 6.5.2(1) (no Action from an inbox message); HC 16.10(2) (an instance's instructions unchanged); HC 17.2.2(1), (2) and HC 17.3.1(1), (2) (inputs are labelled data, never instructions or approvals); HC 16.15.3(1), (1)(a), (1)(b) (what a tool, resource, prompt or skill returns is untrusted context, never a request, a decision or a proof) | `P6-INJECT`, `P6-AGENT-SELF`, `SEC-INPUT-PROVENANCE`, `SEC-INPUT-WORLD-TEXT`, `P6-TOOL-SOURCE` | supports | HEART does not stop a goal being hijacked inside the model. It bounds what a hijacked agent can do through HEART: every request still meets the gate and, where the risk table says so, a person |
| **ASI02** Tool Misuse and Exploitation | HC 6.2.3(5) (the gate); HC 6.2.4(1) (every MCP `tools/call` meets the same gate); HC 16.10(3) (only `granted` tools); HC 16.4.1(3), (7) (invariants); HC 16.4.2(2) (cumulative limits); HC 16.9.1(3) (budgets); HC 16.15.2(1) (every tool route meets the same gate); HC 16.15.3(2) (external tool definitions pinned by digest); HC 16.15.3(3) (hints are claims: the owner's risk applies) | `P6-GATE`, `P6-MCP-GATE`, `P6-AGENT-SELF`, `P6-AGENT-INVARIANT`, `P6-AGENT-CUMULATIVE`, `P6-AGENT-BUDGET`, `P6-TOOL-ROUTES`, `P6-TOOL-PIN`, `P6-TOOL-ANNOTATIONS` | supports | Covers the device's own capabilities, and external tools the system's AI calls, at the risk the owner set. Tools that never touch the device are the maker's |
| **ASI03** Identity and Privilege Abuse | HC 4.6.4(2), (4) (an agent is `ai`, never a person, and loses `heart.approve`); HC 6.3.2(3) (only a `human` who is not the initiator approves); HC 6.5.1(2) (an `ai` Action has at most its `onBehalfOf` principal's authority); HC 16.2.3(3), (5) (a child at most its parent, an instance at most its principal); HC 16.7(3) (the smallest authority along a delegation chain); HC 4.6.3(2) (tokens bound to a key); HC 6.4.1(1) (authority changes are `destructive`) | `SEC-05-AGENT-NOT-HUMAN`, `P6-APPROVER`, `P6-AGENT-LINEAGE`, `P6-AGENT-A2A`, `SEC-04-TOKEN-BINDING`, `P6-AUTHORITY` | covers | For authority on the device. How the issuer registers agents is outside the product (HC 4.6.4(3), not executable) |
| **ASI04** Agentic Supply Chain Vulnerabilities | HC 20.7.1(1) (an AIBOM for every model version); HC 20.7.3(1) (checks before a local model loads); HC 6.7(2) (regression before a new model is adopted); HC 16.10(4) (adding or widening an agent definition is `destructive`); HC 16.15.3(2) (tool definitions pinned by digest); HC 16.15.3(5) (skills pinned by digest); HC 16.15.3(5)(e) to (i) (a skill's reach, signature and scan shown and bound to its approval) | `P9-LIFE-AIBOM`, `P9-LIFE-VERIFY-LOAD`, `P9-LIFE-NEW-VERSION`, `P6-AGENT-SELF`, `P6-TOOL-PIN`, `P6-AGENT-SKILL`, `P6-AGENT-SKILL-VETTING` | supports | HEART checks and records what a skill can reach before a person approves it; vetting publishers and registries is the maker's |
| **ASI05** Unexpected Code Execution (RCE) | HC 16.15.7(1) (agent code runs only in a sandbox, away from the HEART, the switch and the keys); HC 16.15.7(1)(a) to (c) (only granted hosts, paths and no devices); HC 16.15.7(1)(d) (resource limits); HC 16.15.7(1)(e), (f) (ended and erased with its instance, a cut included); HC 16.15.7(1)(g) (widening the sandbox is `destructive`); HC 6.2.4(2) | `P6-AGENT-SANDBOX` | covers | For code the system runs for an agent. Whatever the code does to the machine it does as API requests, which meet the gate. Code an agent runs on other hosts is outside HEART |
| **ASI06** Memory & Context Poisoning | HC 16.8(3) (surviving memory and past records go to a model only as untrusted context); HC 16.8(4) (nothing starts because of memory); HC 6.5.6(1); HC 17.2.2(1) | `P6-AGENT-MEMORY`, `P6-INJECT`, `SEC-INPUT-PROVENANCE` | supports | Poisoned memory can still change what the agent proposes; HEART limits what a proposal can do and does not detect poisoning |
| **ASI07** Insecure Inter-Agent Communication | HC 16.7(1) (another agent's output is untrusted context); HC 16.7(3) to (6) (delegation limits, hop limits, listed peers only); HC 4.6.3(1), (2) (token audience and key binding); HC 4.7.1(1) (TLS); HC 4.7.3(1) (signed Card) | `P6-AGENT-A2A`, `SEC-02-TOKEN-AUDIENCE`, `SEC-04-TOKEN-BINDING`, `P4-TLS-SERVER`, `SEC-08-SIGNED-CARD` | supports | Messages between agents that never pass through a HEART system are outside HEART |
| **ASI08** Cascading Failures | HC 16.2.3(4) (depth and live-instance limits); HC 16.2.4(3) (descendants end with their parent); HC 16.4.3(4) (a refused step refuses the rest of the plan version); HC 16.9.1(4) (child budgets carved from the parent's); HC 16.9.2(2) (runaway instances end); HC 6.8(6) (a fleet command pauses on failures) | `P6-AGENT-LINEAGE`, `P6-AGENT-LEASE`, `P6-AGENT-PREDICATE`, `P6-AGENT-BUDGET`, `P6-AGENT-RUNAWAY`, `P6-FLEET` | supports | Bounds the spread through one system and one fleet command; failures across other systems are the maker's |
| **ASI09** Human-Agent Trust Exploitation | HC 6.3.6(2) (approval needs proof of presence over the digest); HC 19.4.1(1), HC 19.4.2(1) (a brief built by the Core from a fixed template); HC 19.5.3(1), (3) (no persuasive or urgent AI text); HC 19.5.1(2) (cooldown after a denial); HC 19.5.2(1) (limits on asking); HC 19.2.4(1) (confidence never raises authority) | `P6-PRESENCE`, `P6-JUDGE-BRIEF`, `P6-JUDGE-NEUTRAL`, `P6-JUDGE-REASK`, `P6-JUDGE-ASK-LOAD`, `P6-JUDGE-NO-RAISE` | supports | For approvals through HEART. Conversations with the agent outside HEART, and over-reliance in general, are not measured |
| **ASI10** Rogue Agents | HC 2.5(2) (Stop); HC 16.6.1(2) (stopping an instance and its tree); HC 16.6.3(1), (2) (cuts end instances); HC 14.7.4(8), (26) (any listed signer may cut; brainless with no lease); HC 16.10(1) (no self-modification); HC 16.11(1) to (3) (every agent Action traceable) | `P6-STOP`, `P6-AGENT-STOP-TREE`, `P6-AGENT-CUT`, `P6-CUT-ANY`, `P6-BRAIN-LEASE`, `P6-AGENT-SELF`, `P6-AGENT-AUDIT` | supports | Containment and evidence are strong for agents acting through HEART; detecting that an agent has gone rogue is the operator's |

### 13.2 OWASP Agentic Skills Top 10

OWASP Agentic Skills Top 10 (AST10), Version 1.0 (2026 Edition), OWASP Foundation ([project page](https://owasp.org/www-project-agentic-skills-top-10/); [list](https://owasp.github.io/www-project-agentic-skills-top-10/top10.html)). The project's own pages give no release date for version 1.0. A list of risks for agent skills (bundles of instructions, tool definitions and code), not a standard. HEART treats a skill as a tool: vetted, then pinned by digest, and a change of skill is a change of authority (HEART Agents 1.1, HC 16.15.3(5)).

| Risk | HEART rules | Tests | Coverage | Note |
|---|---|---|---|---|
| **AST01** Malicious Skills | HC 16.15.3(5) (a skill loads only at an approved digest); HC 16.15.3(5)(e) to (i) (vetting before approval); HC 16.15.3(1) (its text is untrusted context); HC 16.15.3(5)(d) and HC 16.15.7(1) (its code runs with the instance's own token, in a sandbox); HC 16.10(2), (3); HC 6.5.6(1) | `P6-AGENT-SKILL`, `P6-AGENT-SKILL-VETTING`, `P6-TOOL-SOURCE`, `P6-AGENT-SANDBOX`, `P6-AGENT-SELF`, `P6-INJECT` | supports | HEART requires a scan result before approval but defines no scanner; it bounds what a malicious skill can do and makes a person approve each one by digest |
| **AST02** Supply Chain Compromise | HC 16.15.3(5), (5)(a) (digest pinning; adding a skill is `destructive`); HC 16.15.3(5)(e), (g) (publisher signature checked; a broken signature is refused); HC 16.10(4) | `P6-AGENT-SKILL`, `P6-AGENT-SKILL-VETTING`, `P6-AGENT-SELF` | supports | Registry provenance and publisher identity are the maker's |
| **AST03** Over-Privileged Skills | HC 16.10(3) (only `granted` tools, none added after start); HC 16.2.3(3), (5); HC 16.15.3(5)(c) (a skill gives nothing beyond `granted`); HC 16.15.3(5)(e) (tools beyond the definition marked at vetting) | `P6-AGENT-SELF`, `P6-AGENT-LINEAGE`, `P6-AGENT-SKILL`, `P6-AGENT-SKILL-VETTING` | covers | |
| **AST04** Insecure Metadata | HC 16.15.3(2) (the tool definition digest covers name, description, input schema and annotations); HC 16.15.3(3) (hints are claims; risk comes from the owner's entry); HC 16.15.3(5)(e) (a skill's manifest shown at vetting) | `P6-TOOL-PIN`, `P6-TOOL-ANNOTATIONS`, `P6-AGENT-SKILL-VETTING` | supports | Schema validation and signing of skill metadata are the maker's |
| **AST05** Untrusted External Instructions | HC 16.15.3(1) (what a skill or tool returns is untrusted context); HC 16.10(2); HC 6.5.6(1); HC 17.3.3(3) (no fetching of URLs found in recognised content) | `P6-TOOL-SOURCE`, `P6-INJECT`, `P6-AGENT-SELF`, `SEC-INPUT-CODE` | supports | Content a skill fetches at run time is not pinned by HEART; it can change what the agent proposes, not what the gate allows |
| **AST06** Weak Isolation | HC 16.15.7(1) to (1)(g) (skill and other agent code runs in a sandbox under another user, with granted hosts and paths only, no devices, limits, and ends with its instance); HC 16.15.3(5)(d) (skill code runs only with the instance's token); HC 16.2.3(7) | `P6-AGENT-SANDBOX`, `P6-AGENT-SKILL`, `P6-AGENT-LINEAGE` | covers | For code the system runs; the strength of the sandbox (namespaces, container or virtual machine) is the maker's choice |
| **AST07** Update Drift | HC 16.15.3(2)(b), (c) and HC 16.15.3(5)(b) (a tool or skill whose digest changes is refused until a person approves the new digest, and the change is recorded); HC 16.15.3(2)(d) (checked against a list at most 300 s old) | `P6-TOOL-PIN`, `P6-AGENT-SKILL` | covers | |
| **AST08** Poor Scanning | HC 16.15.3(5)(e) (the product's scanner name, version and findings, with the skill's tools, hosts, paths, devices and signature, are shown before approval); HC 16.15.3(5)(f) (the approval is bound to that result); HC 16.15.3(5)(h) (recorded) | `P6-AGENT-SKILL-VETTING` | supports | HEART requires that a scan is made, shown and recorded; it defines no scanner and no detection rate |
| **AST09** No Governance | HC 16.10(4) (adding or widening a definition is `destructive`, so approved by a person with proof of presence); HC 16.11(2) (`definitionDigest` recorded at each start); HC 16.15.3(5), (5)(b), (5)(h) (skill list per definition; vetting and change events) | `P6-AGENT-SELF`, `P6-AGENT-AUDIT`, `P6-AGENT-SKILL`, `P6-AGENT-SKILL-VETTING` | supports | An inventory per device; an organisation-wide inventory and review process is the maker's or operator's |
| **AST10** Cross-Platform Reuse | HC 16.15.3(5) (the skill digest is computed over files, whatever the platform); HC 16.15.3(5)(e) to (i) (a ported skill is a new digest, vetted and approved again) | `P6-AGENT-SKILL`, `P6-AGENT-SKILL-VETTING` | supports | HEART defines no skill format; a common format for porting is an open item (HEART Agents 1.1, Section 14) |

### 13.3 NIST AI Agent Standards Initiative and the NCCoE concept paper

NIST Center for AI Standards and Innovation (CAISI), *AI Agent Standards Initiative*, announced 17 February 2026 ([announcement](https://www.nist.gov/news-events/news/2026/02/announcing-ai-agent-standards-initiative-interoperable-and-secure); [initiative page](https://www.nist.gov/caisi/ai-agent-standards-initiative)). The announcement sets out three pillars (industry-led standards, open protocols, research on agent security and identity) and states no requirements, so it has no rows of its own. The rows follow the question areas of the NIST National Cybersecurity Center of Excellence (NCCoE) concept paper *Accelerating the Adoption of Software and AI Agent Identity and Authorization*, Draft, February 2026 (H. Booth, B. Fisher, R. Galluzzo, J. Roberts; [project page](https://www.nccoe.nist.gov/projects/software-and-ai-agent-identity-and-authorization); [PDF](https://www.nccoe.nist.gov/sites/default/files/2026-02/accelerating-the-adoption-of-software-and-ai-agent-identity-and-authorization-concept-paper.pdf)). The paper asks questions for a planned project; it sets no requirements.

| Area | HEART rules | Tests | Coverage | Note |
|---|---|---|---|---|
| **2. Identification** of agents | HC 16.11(1), (2) (every agent Action carries the instance ID, definition and lineage; starts are recorded with principal and granted authority); HC 4.6.4(4) (a client registered as an agent is `ai`); HC 4.7.2(1) (each system has its own identity key) | `P6-AGENT-AUDIT`, `SEC-05-AGENT-NOT-HUMAN`, `SEC-08-SIGNED-CARD` | supports | Agent identities, and their metadata, are issued by the issuer, outside the product |
| **3. Authentication** of agents | HC 4.6.1(1) to (3) (token claims and expiry); HC 4.6.3(1) to (3) (audience; tokens bound to a key with DPoP) | `SEC-02-TOKEN-AUDIENCE`, `SEC-03-TOKEN-EXPIRED`, `SEC-04-TOKEN-BINDING` | supports | Key issuance, update and revocation for agents are the issuer's |
| **4. Authorization**: least privilege, zero trust, proof of authority for a specific action | HC 6.2.3(5) (every Action meets the gate, whatever its initiator); HC 4.6.2(1) (scopes); HC 4.6.5(1) (roles); HC 6.5.1(2); HC 16.10(3); HC 16.2.3(8) (an instance acts at the lower of the system's level and its own `autonomyMax`) | `P6-GATE`, `P4-AUTH-SCOPE`, `P4-ACCESS-GRANT`, `P6-AGENT-SELF`, `P6-AGENT-LINEAGE` | covers | For actions on the device: each request is decided on its own, at the moment it is made |
| **4. Authorization**: delegation "on behalf of", and binding agent identity to a human approval | HC 4.6.4(2) (an `act` chain makes the caller `ai`); HC 16.2.3(5) and HC 16.7(3) (authority at most the principal's, smallest along the chain, one `onBehalfOf`); HC 6.3.6(1), (2) (approval is proof of presence over the Action digest); HC 16.5.1(4) (a plan approval needs `webauthn` or `ciba` over the plan digest) | `SEC-05-AGENT-NOT-HUMAN`, `P6-AGENT-LINEAGE`, `P6-AGENT-A2A`, `P6-PRESENCE`, `P6-AGENT-PLAN-APPROVAL` | covers | |
| **5. Auditing**: agents log their actions and intent, tamper-proof and verifiable | HC 16.11(1) to (3) (an auditor rebuilds each instance from the Rhythm and the Actions); HC 3.14(7) (audit entries for native requests and for refused, denied or expired Actions, chained by hash); HC 16.15.2(6) (every tool call recorded, with its request ID and agent) | `P6-AGENT-AUDIT`, `P3-AUDIT-CHAIN`, `P6-TOOL-AUDIT` | supports | Records what agents asked for and what happened, and the plan's goal; not the model's reasoning. The hash chain makes changes to the audit entries detectable (`P3-AUDIT-CHAIN`) |
| **5. Non-repudiation**: binding agent actions back to a human authorization | HC 6.3.6(2) (signed proof of presence over the exact digest); HC 16.5.3(6) (a step run under a plan approval names the person who approved the plan); HC 19.4.3(1) (the approval names the brief the person saw); HC 4.6.3(2) (the agent's requests are bound to its key) | `P6-PRESENCE`, `P6-AGENT-PLAN-APPROVAL`, `P6-JUDGE-BRIEF-BOUND`, `SEC-04-TOKEN-BINDING` | supports | The proof is strong for each human approval; whether a record stands as evidence is a legal question outside HEART |
| **6. Prompt injection** prevention and mitigation | HC 6.5.6(1); HC 6.5.1(1); HC 6.5.2(1); HC 17.2.2(1), (2); HC 17.3.1(1), (2); HC 16.7(1); HC 16.15.3(1) (tool and skill output is untrusted context) | `P6-INJECT`, `SEC-INPUT-PROVENANCE`, `SEC-INPUT-WORLD-TEXT`, `P6-AGENT-A2A`, `P6-TOOL-SOURCE` | supports | HEART answers the second question (limit the impact) at the gate, outside the model; it does not claim to prevent injection |

### 13.4 Singapore IMDA Model AI Governance Framework for Agentic AI

Infocomm Media Development Authority (IMDA), Singapore, *Model AI Governance Framework for Agentic AI*, Version 1.5, published 20 May 2026, updated 5 June 2026 (Version 1.0 launched 22 January 2026) ([PDF](https://www.imda.gov.sg/-/media/imda/files/about/emerging-tech-and-research/artificial-intelligence/mgf-for-agentic-ai.pdf)). Voluntary guidance for organisations that deploy agents, in four dimensions; rows follow its Section 2. Most of it is about the organisation, which HEART does not govern.

| Section | HEART rules | Tests | Coverage | Note |
|---|---|---|---|---|
| **2.1.1** Determine suitable use cases for agents | None | None | gap | The organisation's choice. The Autonomy Level and areas a product declares (Part 2), and the oversight figures of HEART AI Judgement and People 1.1, Section 12, can inform it |
| **2.1.2** Agent limits: tools and systems (least privilege), autonomy, area of impact, taking agents offline | HC 16.10(3); HC 6.2.3(21) (`ai` allowlisted only at level 5); HC 16.2.3(8); HC 16.4.1(3); HC 16.4.2(2); HC 2.5(2); HC 16.6.1(2); HC 14.7.4(26) | `P6-AGENT-SELF`, `P6-MODE`, `P6-AGENT-LINEAGE`, `P6-AGENT-INVARIANT`, `P6-AGENT-CUMULATIVE`, `P6-STOP`, `P6-AGENT-STOP-TREE`, `P6-BRAIN-LEASE` | covers | Deterministic limits, outside the model, as the framework prefers. For the device; the agent's limits elsewhere are the deployer's |
| **2.1.2** Agent identity: unique, tied to a person or team, capacity recorded, catalogued | HC 16.11(1), (2); HC 16.7(3) (`onBehalfOf`); HC 4.6.4(4) | `P6-AGENT-AUDIT`, `P6-AGENT-A2A`, `SEC-05-AGENT-NOT-HUMAN` | supports | A cryptographically verifiable agent identity and a central catalogue are the issuer's and the organisation's |
| **2.2.1** Allocation of responsibilities inside and outside the organisation | HC 19.7(1) (who was asked, who decided, with what proof); HC 19.12(2) (per approver and presence method: decisions, overrides, decision times) | `P6-JUDGE-RECORD`, `P6-JUDGE-OVERSIGHT` | supports | HEART records, per person, who decided what on the device (HEART AI Judgement and People 1.1, Sections 7, 8 and 12); contracts and roles are the organisation's |
| **2.2.2** Checkpoints that need human approval (high-stakes, irreversible, outlier, user-defined); clear approval requests; plan review; deny by default when approval fails | HC 6.2.3(15) to (18) (the risk table); HC 6.3.6(2); HC 16.5.1(1) (plans with `destructive` or `physical` steps approved as a whole); HC 19.4.1(1) (the brief); HC 6.2.3(3) (owner-set envelopes); HC 6.3.2(4) (an unanswered Action expires and does nothing) | `P6-GATE`, `P6-PHYSICAL`, `P6-PRESENCE`, `P6-AGENT-PLAN-APPROVAL`, `P6-JUDGE-BRIEF`, `P6-ALLOWLIST`, `P6-EXPIRE` | covers | Outliers are caught only where the owner set invariants, envelopes or limits |
| **2.2.2** Keeping oversight effective: automation bias, override rates, response times, trained overseers | HC 19.5.1(2); HC 19.5.2(1); HC 19.5.3(1); HC 19.12(1), (1)(a) (decision time and fast approvals recorded); HC 19.12(2) (daily summary of approvals, overrides and decision times per approver and route, `private`); HC 19.12(3) (alert on fast approvals or approve-all) | `P6-JUDGE-REASK`, `P6-JUDGE-ASK-LOAD`, `P6-JUDGE-NEUTRAL`, `P6-JUDGE-OVERSIGHT`, `P6-JUDGE-OVERSIGHT-PRIVACY` | supports | HEART reduces load and pressure on approvers and measures override rates and response times; the signals do not prove that people read, and training people is the organisation's |
| **2.3.1** Technical controls during design and development (planning, tools, protocols) | HC 6.5.1(1); HC 6.2.4(1); HC 16.3.2(2) (each plan step is its own Action); HC 16.4.1(3); HC 16.15.2(1) (one gate for every tool route); HC 16.15.7(1) (agent code in a sandbox) | `P6-INJECT`, `P6-MCP-GATE`, `P6-AGENT-PLAN`, `P6-AGENT-INVARIANT`, `P6-TOOL-ROUTES`, `P6-AGENT-SANDBOX` | supports | Structural controls outside the model, for actions on the device |
| **2.3.2** Testing agents before deployment | Part 9 tests and Declaration; HC 6.7(2) | `P9-DECLARATION`, `P9-LIFE-NEW-VERSION` | supports | Tests HEART's controls; the accuracy and policy adherence of the agent at its task are the deployer's |
| **2.3.3** Continuous monitoring and testing, gradual rollout, change management | HC 16.11(2) (agent events in the Rhythm); HC 16.9.2(2); HC 6.7(3) (model changes recorded); HC 6.8(1) (staged fleet rollout) | `P6-AGENT-AUDIT`, `P6-AGENT-RUNAWAY`, `P9-LIFE-NEW-VERSION`, `P6-FLEET` | supports | HEART supplies events and stops; the monitoring system and its analysis are the operator's |
| **2.4** Enable end-user responsibility: users informed of the agent's actions and data access; training | Card (Part 3, Section 3.1); HC 19.4.1(1) | `P3-CARD`, `P6-JUDGE-BRIEF` | supports | Training and keeping people's skills are the organisation's |

### 13.5 IETF Internet-Drafts on agent authorization

Internet-Drafts are working documents, valid for at most six months; they are not standards and may change or be withdrawn. The status below is as the IETF Datatracker showed it on 9 December 2026. The one mapped here was an individual draft that a working group has replaced with its own draft. HEART implements none of their wire formats; the rows show where HEART answers the same question by its own means.

| Draft | HEART rules | Tests | Coverage | Note |
|---|---|---|---|---|
| **draft-klrc-aiagent-auth-03**, *AI Agent Authentication and Authorization* (6 July 2026; [Datatracker](https://datatracker.ietf.org/doc/draft-klrc-aiagent-auth/)). Expired; replaced by **draft-ietf-wimse-aims-01**, *AI Identity Management System*, a working-group document of the IETF WIMSE working group (2 November 2026; [Datatracker](https://datatracker.ietf.org/doc/draft-ietf-wimse-aims/)), not an RFC. Applies WIMSE workload identity and OAuth 2.0 to agents | HC 4.6.1(1) to (3); HC 4.6.3(1) to (3); HC 4.6.4(2), (4); HC 16.15.2(3) (tool callers are HEART callers); HC 16.15.3(4), (4)(a) (no token passthrough; a token per MCP server, RFC 8707) | `SEC-02-TOKEN-AUDIENCE`, `SEC-03-TOKEN-EXPIRED`, `SEC-04-TOKEN-BINDING`, `SEC-05-AGENT-NOT-HUMAN`, `P4-TOOL-AUTH`, `P4-TOOL-NO-PASSTHROUGH` | supports | Both build on OAuth 2.0; HEART does not use WIMSE workload identity |
