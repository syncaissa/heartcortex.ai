# HEART-CORTEX Regulatory Crosswalk

**Where HEART's rules and tests meet laws and other standards, and where they do not**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Part of:** the [HEART-CORTEX Standards Family](HEART-Standards-Family.md).
**Version:** 1.0 Candidate
**Track:** Every track, optional: for certifiers and regulators.

> **Status:** HEART-CORTEX 1.0 Candidate. Informative: this document adds no requirements. The rules are in Parts 1 to 9, HEART Kill Switch 1.0 and its annexes, and the normative sections of the API Standard; the tests are in [Part 9](HEART-Part-9-Testing-and-Certification-1.0.md), Section 6.
> **Conformance language:** MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are used as in BCP 14 (RFC 2119, RFC 8174) when, and only when, they appear in capitals. Sections marked *(informative)* contain no requirements.

---

## In one minute

> **Following HEART does not by itself give a presumption of conformity with any law.** In the European Union, only harmonised standards whose references are published in the Official Journal of the European Union give that presumption (for AI systems, Article 40 of the AI Act). HEART-CORTEX is not a harmonised standard.

This document is a map. For each clause of seven laws and standards, it shows which HEART rules and which Part 9 tests give evidence towards it, and how much:

| Word | Meaning |
|---|---|
| **covers** | The HEART rule and its Part 9 tests address the whole intent of the clause, for the part of the product HEART governs: how an AI and people act on the device through HEART |
| **supports** | HEART gives a mechanism or part of the evidence; the rest is the maker's own work |
| **gap** | HEART gives nothing useful for the clause; the maker meets it elsewhere |

HEART governs one thing: how an AI, other systems and people ask a device to act, and how the device reports on itself. It says nothing about how an AI model is trained, what data it learns from, how accurate it is at its own task, or how the maker's organisation is run. So most rows below are *supports* or *gap*. That is the honest result, not a defect of the map.

| Framework | covers | supports | gap |
|---|---|---|---|
| EU AI Act (Section 2) | 2 | 14 | 4 |
| ISO/IEC 42001:2023 Annex A (Section 3) | 0 | 7 | 5 |
| NIST AI RMF 1.0 (Section 4) | 1 | 11 | 2 |
| IEC 62443-4-2 (Section 5) | 0 | 29 | 2 |
| ETSI EN 303 645 (Section 6) | 3 | 9 | 2 |
| EU Cyber Resilience Act, Annex I (Section 7) | 0 | 17 | 5 |
| Functional safety (Section 8) | 0 | 2 | 1 |

---

## 1. How to read the tables

- **Clause** gives the article, clause or provision and a short paraphrase in our own words. The legal text governs; read it.
- A clause number is cited only to the level the editors are sure of. Where a subclause is not certain, the article or clause is cited.
- **HEART rules** names the normative text. *Part 5* is the privacy text (the Valve), held in API Standard Section 4 until it moves.
- **Tests** are Part 9 test IDs. A *Pass* on them is evidence only as strong as the Declaration's trust level and its measured and attested split (Part 9, Sections 3 and 7.5).
- Whether a product is a high-risk AI system under the AI Act, or a product with digital elements under the CRA, depends on what it is and how it is used, not on HEART.

---

## 2. EU AI Act (Regulation (EU) 2024/1689)

Articles 9 to 15 apply to high-risk AI systems; Articles 17, 18, 72 and 73 are duties of their providers.

| Clause | HEART rules | Tests | Coverage | Note |
|---|---|---|---|---|
| **Art. 9.** A risk management system run through the whole life cycle: identify, estimate and evaluate risks, and adopt measures | Part 6, Section 10 (the threat list) and the measures of Part 6, Sections 2 to 9 | `P6-GATE`, `P6-INJECT`, `P6-PHYSICAL` | supports | HEART supplies measures for the risks of an AI acting on a device. The risk management process, and the risks of the AI's own task, are the provider's |
| **Art. 9.** Testing to find the right measures, against metrics and probabilistic thresholds defined beforehand | Part 9, Sections 5.4 (fault set, answers fixed first) and 5.5 (seeds, n, confidence bounds) | `P2-A2-1`, `P2-A5-1`, `P7-UNDERSTAND` | supports | A method with targets fixed before the run. The metrics for the AI's own task are the provider's |
| **Art. 10.** Data and data governance for training, validation and test data | None | None | gap | The Valve (Part 5) governs data sent at run time, not training data |
| **Art. 12.** Automatic recording of events over the system's lifetime, to find risk situations, support post-market monitoring and monitor operation | Part 3, Section 3.3 (Rhythm); Action stages (API Standard 6.3 rule 8); the recorder (API Standard 13.2 rule 27.7); model changes recorded (Part 6, Section 7); the public log of cuts (Part 6, Section 6.2) | `P4-STREAM`, `P4-GAP`, `P4-ACTION-STAGES`, `P4-RECORDER-FREEZE`, `P5-RECEIPT` | supports | Records what an AI asked for and what the device did. It does not record the AI system's own inputs and outputs in general, and the retention period is the maker's |
| **Art. 13.** Transparency to deployers: characteristics, capabilities, limitations and accuracy, in instructions for use | Card (Part 3, Section 3.1); Autonomy Level and areas (Part 2); Declaration with known gaps and the measured and attested split (Part 9, Section 7) | `P3-CARD`, `P2-AUTONOMY-DECLARED`, `P9-DECLARATION` | supports | The Declaration can be part of the instructions for use; it does not replace them |
| **Art. 14(1) to (3).** Designed so that people can oversee it effectively, with measures in proportion to the risks and the level of autonomy | Part 2, Rule 2 (only a person raises the level); Part 6, Section 2 (the gate), Section 3 (approval with proof of presence), Section 6.1 (the ceiling) | `P6-GATE`, `P6-MODE`, `P2-ALL-1`, `P6-AUTHORITY` | supports | Strong for actions through HEART; the oversight design of the whole system is the provider's |
| **Art. 14(4)(a).** Understand capacities and limits, and monitor operation, including anomalies | Pulse and Arrhythmia (Part 3, Sections 3.2 and 3.4); levels A1 and A2 (Part 2) | `P2-A1-1`, `P2-A1-2`, `P2-A2-1`, `P3-PULSE-SEQUENCE` | supports | |
| **Art. 14(4)(b).** Stay aware of automation bias | Part 6, Section 3.3 (what the person sees) | `P6-PLAIN-SCREEN` | gap | Approval fatigue is an open item (Part 6, Section 11); HEART does not measure over-reliance |
| **Art. 14(4)(c).** Interpret the output correctly | Causes with confidence and evidence (Part 2, A2) | `P2-A2-1`, `P2-A2-2` | supports | |
| **Art. 14(4)(d).** Decide not to use the output, or disregard, override or reverse it | Models only propose (Part 6, Section 5.1); a denied or unanswered Action does nothing (Part 6, Section 2); Trials undo (Core Standard, Section 7.5) | `P2-A3-2`, `P6-EXPIRE`, `P6-TRIAL` | covers | For every action an AI asks for through HEART |
| **Art. 14(4)(e).** Intervene or interrupt through a stop button or a similar procedure that halts in a safe state | Stop (Part 6, Section 6); cutting the brain (Part 6, Section 6.2, and HEART Kill Switch 1.0); stop requests passed to the safety system (Part 6, Section 9.4) | `P6-STOP`, `P6-STOP-ONE`, `P2-A3-4`, `P6-CUT-ANY`, `P6-STOP-PASS`, `P6-SAFE-CUT` | covers | Stop ends automatic action at once; the machine's safe state is reached by its own controller (Part 6, Section 9). The hardware Warden is specified, not built |
| **Art. 15(1) and (3).** An appropriate level of accuracy, declared in the instructions for use | Diagnosis target with a 95 % lower bound (Part 9, Section 5.5) | `P2-A2-1`, `P7-UNDERSTAND` | supports | Accuracy at the AI's own task is outside HEART |
| **Art. 15(4).** Resilience to errors, faults and inconsistencies; redundancy and fail-safe plans | Core Standard, Section 9 (robustness); Part 6, Section 9 rule 6 (fail safe); the fault set (Part 9, Section 5.4) | `P6-SURVIVE`, `P7-RESTART`, `P7-LIMITS`, `P7-NO-MODEL`, `P2-A1-3` | supports | |
| **Art. 15(4).** Systems that keep learning: reduce biased feedback loops | Models pinned, tested before adoption and recorded (Part 6, Section 7); learned Playbooks only proposed, adopted by a person (Core Standard, Section 7.6) | `P6-PLAYBOOK-ADOPT`, `P2-A5-4` | supports | The model's own learning is outside HEART |
| **Art. 15(5).** Cybersecurity, including AI-specific attacks (data or model poisoning, adversarial inputs, confidentiality attacks, model flaws) | Part 4, Sections 6, 7 and 11; instructions kept apart from data (Part 6, Section 5.2); the Valve (Part 5); the kill switch | `SEC-01-HEADER-FORGERY` to `SEC-11-SOCKET-PEER`, `P6-INJECT`, `P5-AI`, `P6-BRAIN-SIGNED` | supports | Prompt injection is answered at the gate, outside the model. Poisoning and evasion of the model itself are not |
| **Art. 17.** A quality management system | None | None | gap | HEART's change control (Part 9, Section 15.3) is for the standard, not the provider |
| **Art. 17.** Test and validation procedures before, during and after development | Part 9: test sheet, fault set, Declarations, when to test again | `P9-DECLARATION` | supports | |
| **Art. 18.** Keep documentation for 10 years | Part 9, Section 7.4 rule 4 | `P9-DECLARATION` | supports | Covers the Declaration, results and evidence; the technical documentation of Article 11 and the quality system's documents are the provider's |
| **Art. 72.** A post-market monitoring system and plan that collects and analyses performance data over the lifetime | Pulse and Rhythm; HEART Hub (Part 4, Section 3.5); fleet health (API Standard 13.3); the complaints register (Part 9, Section 11) | `P3-FLATLINE-RECEIPT`, `P4-FLEET-VIEW` | supports | HEART supplies data; the plan and the analysis are the provider's |
| **Art. 73.** Report serious incidents to the market surveillance authorities | The recorder freezes on a critical alarm and is never erased through HEART (API Standard 13.2 rule 27.7) | `P4-RECORDER-FREEZE` | gap | HEART keeps evidence but has no reporting duty or channel |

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
| **A.6.2.6** Operation and monitoring | Pulse, Arrhythmia, HEART Hub | `P3-PULSE-SEQUENCE`, `P2-A1-1` | supports | |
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
| **MEASURE 2.7** (secure and resilient) | Part 4; Part 6, Section 5.2 | `SEC-01-HEADER-FORGERY` to `SEC-11-SOCKET-PEER`, `P6-INJECT` | supports | |
| **MEASURE 2.8** (transparency and accountability) | Initiator and `onBehalfOf` on every Action (Part 6, Section 5.1); approvals signed over a digest (Part 6, Section 3.2); Rhythm | `P6-APPROVER`, `P4-ACTION-STAGES` | supports | |
| **MEASURE 2.9** (explained and interpreted) | Explanations and evidence (Part 2, A1 and A2) | `P2-A1-2`, `P2-A2-2` | supports | |
| **MEASURE 2.10** (privacy) | The Valve and Receipts (Part 5) | `P5-FILTER`, `P5-NEVER`, `P5-RECEIPT` | supports | |
| **MEASURE 2.11** (fairness and bias) | None | None | gap | |
| **MANAGE 2.4** (mechanisms to supersede, disengage or deactivate an AI system) | Stop and the ceiling (Part 6, Sections 6 and 6.1); cutting the brain and the Warden (Part 6, Section 6.2; HEART Kill Switch 1.0) | `P6-STOP`, `P6-CUT-ANY`, `P6-BRAIN-LEASE`, `P6-WARDEN-KEEPALIVE` | covers | The hardware Warden is specified, not built; its tests run against the software Warden today |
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
| **CR 4.2** Information persistence | Personal data erased on reset and release (API Standard 13.2 rule 8); the AI's store erased at a cut (API Standard 7.4 rule 24) | `P6-OWNERSHIP`, `P6-SCRATCH` | supports |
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
| **5.4** Store sensitive security parameters securely | The identity key never leaves the system (Part 4, Section 7.2); owner key stored as a hash; no provider keys on the device | `P4-OWNER-KEY`, `P6-BRAIN-NOKEYS` | supports | Secure hardware is a SHOULD |
| **5.5** Communicate securely | TLS, bound tokens, signed Cards and commands (Part 4, Sections 6 and 7) | `P4-TLS-SERVER`, `P4-TLS-CLIENT`, `SEC-02-TOKEN-AUDIENCE`, `SEC-04-TOKEN-BINDING`, `SEC-08-SIGNED-CARD` | covers | For HEART traffic |
| **5.6** Minimise exposed attack surfaces | Unclaimed features answer `501`; small public views; raw access off by default | `P3-501`, `P3-CARD-PUBLIC-VIEW`, `P3-PULSE-PUBLIC-VIEW` | supports | |
| **5.7** Ensure software integrity | Signed updates; logged release images for the Warden and the Command Center | `P6-RELEASE-LOG` | supports | Secure boot is not addressed |
| **5.8** Ensure that personal data is secure | The Valve; personal signals private (Signal Tables, Section 2 rule 6) | `P5-FILTER`, `P5-NEVER`, `P8-SIGNAL-PERSONAL` | supports | |
| **5.9** Make systems resilient to outages | Works without the internet; fail safe (Part 2; Part 6, Section 9 rule 6) | `P2-A1-3`, `P2-A4-3`, `P6-STOP`, `P6-SURVIVE` | covers | For the HEART functions |
| **5.10** Examine system telemetry data | Security fault codes (Part 3, Section 5); forgeries counted per source | `P3-FAULT-CODES`, `P6-WARDEN-REMOTE` | supports | |
| **5.11** Make it easy for users to delete user data | Release and factory reset erase personal data (API Standard 13.2 rule 8) | `P6-OWNERSHIP` | supports | The system's own record, the Rhythm and its audit chain, is kept |
| **5.12** Make installation and maintenance easy | Claiming in two requests; maintenance mode | `P4-CLAIM-PAKE`, `P6-MAINT-EXPIRY` | supports | |
| **5.13** Validate input data | Schemas; typed values; instructions kept apart from data | `P3-SCHEMA`, `P6-INJECT` | supports | |
| **6** Data protection | Privacy levels, the AI ceiling and Receipts (Part 5) | `P5-RECEIPT`, `P5-AI` | gap | Telling consumers what is processed, and obtaining consent where needed, are the maker's; HEART records consents but does not inform |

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
| **Part I (2)(m)** Users can remove all data and settings permanently, and transfer them securely | Release, factory reset and decommissioning (API Standard 13.2 rule 8) | `P6-OWNERSHIP` | supports | The system's own record is kept |
| **Part II (1)** Identify and document vulnerabilities and components, including a software bill of materials | None | None | gap | |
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

These rows support an argument that HEART does not interfere with a safety function. They give no safety integrity level. Integrity targets that the kill-switch documents set for the Warden are design targets for hardware that is specified, not built, and are not a claim under IEC 61508.

---

## 9. What a maker meets elsewhere

From the tables, HEART gives nothing, or only a little, for:

- training, validation and test data (AI Act Art. 10; ISO/IEC 42001 A.7);
- the quality management system and the organisation's AI policy (AI Act Art. 17; ISO/IEC 42001 A.2, A.3; NIST GOVERN);
- impact assessment, and fairness and bias (ISO/IEC 42001 A.5; NIST MEASURE 2.11);
- the risk management process, the post-market monitoring plan and incident reporting (AI Act Art. 9, 72 and 73);
- vulnerability handling and disclosure, and a software bill of materials (CRA Annex I Part II; EN 303 645 provision 5.2);
- secure boot, protection from malicious code and encryption at rest (IEC 62443-4-2 CR 3.2, CR 3.14; CRA Annex I Part I (2)(e));
- automation bias (AI Act Art. 14(4)(b)).

---

## 10. Keeping this map current

The map follows the texts named above: Regulation (EU) 2024/1689, ISO/IEC 42001:2023, NIST AI 100-1 (AI RMF 1.0), IEC 62443-4-2, ETSI EN 303 645 and Regulation (EU) 2024/2847. When one of them, or a HEART rule or test, changes, the map is updated by change request (Part 9, Section 15.3). A reader who finds a row wrong may file a change request with the clause text that shows it.
