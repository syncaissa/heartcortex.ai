# Start Here: Which HEART-CORTEX Track Are You On?

**The one entry page: what HEART is, what is normative, which documents your product needs, and your reading track**

> **Status:** HEART-CORTEX 1.0 Candidate. Informative: this document adds no requirements. The rules are in the normative documents listed below, in "The normative document set". A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are used as in BCP 14 (RFC 2119, RFC 8174) when, and only when, they appear in capitals. Sections marked *(informative)* contain no requirements.

---

## In one minute

**HEART-CORTEX** is an open standard for products, devices and apps that watch their own health and, at higher levels, act on their own or use AI. **HEART** (Holistic Evolving AI for Reconnaissance & Tending) keeps a product healthy; **CORTEX** (Control and Oversight of Reasoning, Trust and EXecution) keeps people in control of its AI. Technical text says HEART for short.

In engineering terms: the product serves a self-description (Card), a health report (Pulse) and alarms with standard fault codes (Arrhythmias); every field has a privacy level that a filter (the Valve) enforces; and anything an AI or a rule proposes passes a reference-monitor gate that needs a present person for risky changes, with a stop control and a kill switch for the AI.

A product claims two things: a **Feature Set** (Basic, Connected or Full) and an **Autonomy Level** (A0 to A5), such as "HEART Connected · A2". The [Standards Family](HEART-Standards-Family.md) maps the nine parts and explains the two scales.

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
| Watches a machine it must never control | A pump station PLC, a 3D printer, an EV charger, a pacemaker: the certified controller decides | **1** |
| Only reports to HEART Hub | A device watched at `heartcortex.ai/device/<id>` | **1** |
| Its owner logs in to see private values or history | A home gateway, an appliance app, a server streaming history to a dashboard | **2** |
| A person changes it through HEART, or approves from afar | A new setpoint, a restart, a firmware update, an approval on HEART Hub | **2** |
| It explains **why** a fault happened, with evidence (A2) | "The filter is blocked, high confidence" | **2** |
| Many systems behind one address, or on a broker | A HEART Gateway, MQTT sensors, webhooks | **2** |
| It **suggests** a fix and waits for a yes (A3), or fixes known problems by adopted rules (A4) | A thermostat proposing a cheaper schedule; a shop server restarting a stuck worker | **3**, Stop 3A |
| It uses an **AI model** to plan or propose, or fixes new problems (A5) | A greenhouse controller asking a model for a watering plan | **3**, Stop 3B |
| One command goes to **many systems**, or it is a **machine that moves** | A fleet rollout; robots, excavators, drones, ships, rovers, spacecraft | **3**, Stop 3C, and its [Part 8](HEART-Part-8-Product-Fit-1.0.md) profile if there is one |

An AI that only explains alerts stays in Track 2. Anyone logging in, or talking through a Gateway, webhooks or MQTT, means at least Track 2. If a rule, another system or an AI starts any change, even one a person then approves, it is Track 3.

---

## Which documents you need

| You are | Documents |
|---|---|
| Building any HEART (Track 1) | Parts 1, 2, 3, 4, 5 and 9; Part 6, Section 9 (stay out of safety functions); [HEART Basic on one page](HEART-Basic-Profile-1.0.md) as the summary; HEART Hub if you report to it |
| Building a Connected product (Track 2) | Track 1's, plus Part 6, Sections 2, 3 and 10; the API Standard sections for the modules you offer; Signal Tables if you serve many signals |
| Building a Full product (Track 3) | Track 2's, plus all of Part 6; Part 7 (HEART Core) if you embed it; HEART Kill Switch 1.0 with Command Center and Warden if an AI model works at A3 or above; Part 8 for a machine with a profile |
| Writing a tool that talks to HEARTs | Parts 1, 3, 4 and 5 |
| A buyer or product manager | Part 1 and Part 2, "In one minute"; Part 9, Sections 2 and 8.1; for a machine, Part 8 |
| Responsible for privacy or compliance | Parts 5 and 6 (Section 10); HEART Hub, Section 8; the [Regulatory Crosswalk](HEART-Regulatory-Crosswalk-1.0.md) |
| Testing or certifying a product | Part 9, the track page that matches the claim, and the Regulatory Crosswalk |

---

## The normative document set

HEART-CORTEX 1.0 Candidate is these documents. A requirement lives in exactly one of them; where another document repeats it, it points there, and the repeat is informative.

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
| [Safety Case](HEART-Kill-Switch-Safety-Case-1.0.md), [Traceability](KILL-SWITCH-TRACEABILITY.md), [Kill switch in one page](HEART-Kill-Switch-In-One-Page.md), [Security Rules Explained](HEART-Security-Rules-Explained-1.0.md), [Design Note 1](HEART-Design-Note-1-Brain-and-Heart.md), [HEART Basic on one page](HEART-Basic-Profile-1.0.md), this page, the track pages, [Standards Family](HEART-Standards-Family.md), [README](README.md) | Informative |
| [Regulatory Crosswalk](HEART-Regulatory-Crosswalk-1.0.md) | Informative |

There is no "the Part prevails" rule. When a requirement appears in two places, exactly one is normative and the other points to it; a difference between them is a defect to report.

---

## How to read a track page

Every track page has the same seven parts: who it is for; what you will build; what to read, in order, with times; what you can skip; templates and simulators; the Part 9 tests that apply, with weights; and the finish line. Times assume about 150 words a minute.

## Disclaimer

Although care has been taken to make this standard, its reference implementation, templates, proofs and results accurate, they are provided "as is", without warranty of any kind, express or implied, including fitness for a particular purpose. Products, environments, hardware, models and conditions of use vary widely, and the tests and proofs cover only the models, configurations and conditions they state. Anyone who uses HEART-CORTEX, in whole or in part, is solely responsible for testing it thoroughly for their own product, environment and applicable regulations, and for the safety of what they build. Liability for any use lies solely with the user; the author and Syncaissa Systems Inc. accept no liability for any loss, damage or injury arising from it.
