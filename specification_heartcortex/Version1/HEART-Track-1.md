# HEART-CORTEX Track 1

**For products that watch themselves and tell a person: what to read, what to skip, and when you are done**

**Read first:** [Start Here](HEART-Start-Here.md), to check that this is your track.
**Next track:** [Track 2](HEART-Track-2.md).

> **Status:** HEART-CORTEX 1.0 Candidate. Informative: this reading guide adds no requirements. The rules are in the normative documents it points to ([Start Here](HEART-Start-Here.md), "The normative document set"). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

---

## In one minute

Track 1 is the smallest HEART: the product **knows when it is unwell and tells a person**, and nothing outside it can change it through HEART. It claims Feature Set `basic` and Autonomy Level A1 ("Aware"). A template does almost all of it; you write one function: "is my product doing its main job?" Reading: about 2 hours. Claim when done: *HEART Basic · A1 · self-tested*.

---

## 1. Who it is for

Products whose HEART **only watches and reports**: small sensors and trackers, microcontrollers with a serial port, simple appliances, simple software, and machines a certified controller runs while HEART only watches (a pump station PLC, a 3D printer, an EV charger, a pacemaker). [Start Here](HEART-Start-Here.md), "Find your track", has the examples. If anyone needs to **log in**, **change**, **restart** or **approve** something through HEART, read [Track 2](HEART-Track-2.md) as well.

---

## 2. What you will build

A Card, a Pulse (health report), Arrhythmias (alarms) with standard fault codes, Minimum Tending (A1: notice, raise, explain, tell a person, offline) and the Valve's public view, at `GET /.well-known/heart-card.json` on port 43278. Optionally, reporting to HEART Hub, or HEART Line for a microcontroller. [HEART Basic on one page](HEART-Basic-Profile-1.0.md) lists the operations, messages and options exactly; the reading list below gives the normative sections. You will **not** build logins, history, approvals, actions, AI or fleets.

---

## 3. What to read, in order

| # | Document | Read these sections | Time | Why |
|---|---|---|---|---|
| 1 | [Start Here](HEART-Start-Here.md) | All | 5 min | Make sure Track 1 is enough |
| 1a | [HEART Basic on one page](HEART-Basic-Profile-1.0.md) | All | 6 min | The whole of HEART Basic in one page, before the detail |
| 2 | [Part 1: Basics](HEART-Part-1-Basics-1.0.md) | "In one minute", Sections 1, 2, 4, 5 (all of 5.1 to 5.7), 6, 7 and 10 | 20 min | The idea, and every word used later. Section 5 is the glossary: read it slowly. |
| 3 | [Part 2: Autonomy Levels](HEART-Part-2-Autonomy-Levels-1.0.md) | "In one minute", Sections 2 and 3; in Section 4, "A0: Unaware", "A1: Aware" and "A2: Explains"; in Section 5, Rules 2, 4 and 6; Section 8 | 12 min | What A1 asks of you. Read A2 to see what Track 2 adds. |
| 4 | [Part 3: Information Model](HEART-Part-3-Information-Model-1.0.md) | "In one minute", Sections 2, 3.1, 3.2, 3.4, 4, 5.1 to 5.4 (skim the code list in 5.4 for your product), 5.6, 5.7, 7 and 9 | 20 min | The exact shape of the Card, Pulse and alerts, and how to name things |
| 5 | [API Standard](HEART-API-Standard-1.0.md) | Sections 2, 2.1, 4.1, 4.2, 4.3 and 6.1 | 5 min | The Feature Sets and modules, the Valve (the normative text of [Part 5](HEART-Part-5-Privacy-1.0.md)) and a summary of Minimum Tending |
| 6 | [Part 4: Connections](HEART-Part-4-Connections-1.0.md) | "In one minute", Sections 1, 2, 3.1, 3.2, 3.3, 3.5, 4.1, 4.2, 4.3, 4.6, 5, 6.6, 7.1, 7.2 and 13 | 18 min | Ports, the first request, the headers, the error format, the owner key and what a client may do with a device it cannot verify |
| 7 | [Part 4: Connections](HEART-Part-4-Connections-1.0.md) | Section 12 (12.1 to 12.3), **only for a microcontroller** | 4 min | HEART Line v1 and what the bridge must do |
| 8 | [Part 6: Human Control and Safety](HEART-Part-6-Human-Control-and-Safety-1.0.md) | "In one minute" and Section 9 (not 9.1) | 4 min | HEART stays out of safety circuits and control loops. This applies to every product. |
| 9 | [HEART Hub](HEART-Monitor-1.0.md) | "In one minute", Sections 2, 3, 5, 6, 7 (not 7.1) and 8, **only if you report to a monitor site** | 13 min | Claim codes, what is reported, and why only public data leaves |
| 10 | [Part 9: Testing and Certification](HEART-Part-9-Testing-and-Certification-1.0.md) | "In one minute", Sections 2, 3.1, 5.1, 5.2, 7 and 8 (with 8.1) | 13 min | How to test, declare and rate what you built. The tests are listed in Section 6 below. |
| 10a | [Medical Robots and AI Medical Devices](HEART-Medical-Robots-1.1.md) | Sections 1 to 3, 6 and 8, **only for a medical device** (an implant's transmitter, a ventilator, an infusion pump) | 29 min | The `medical` profile: monitoring only, the device's own safety always wins, and health data through the Valve |
| 11 | One guide close to your product | All | 20 min | A worked example from day 1 to *HEART Basic · A1*: [pacemaker](../../guides/Pacemaker.md), [3D printer](../../guides/3D-Printer.md), [EV charger](../../guides/EV-Charger.md) or [water pump station](../../guides/Water-Pump-Station.md) |

**Total:** about 2 hours without the guide, less if you skip items 7 and 9. Item 10a is only for a medical device.

---

## 4. What you can skip, and why

| Skip | Why |
|---|---|
| Part 1, Sections 3, 8, 9 and 11 to 13 | Background. Section 8 is the start of Track 2, Section 9 of Track 3. |
| Part 2, A3 to A5, Rules 1, 3, 5 and 7, Sections 6, 7 and 9 to 12 | They are about systems that act. A Basic product takes no action, so it has nothing to stop. |
| Part 3, Sections 3.3 (Rhythm), 3.5 to 3.7, 5.8 (event types), 6, 8 and 10 to 13 | History and Receipts are Connected (Track 2). Capabilities and Actions are Full (Track 3). |
| Part 4, Sections 4.4, 4.5, 6.1 to 6.5, 7.3, 7.4 and 8 to 11 | Paging, live streams, logins, signed Cards, the Gateway, sockets and MQTT are Track 2. |
| Part 6, Sections 2 to 8, 9.1, 10 and 11 | The gate, approvals and stop are for products that change. |
| The rest of the API Standard | Its section-status table says which sections are normative there and which point to a Part. The rest is for Tracks 2 and 3. |
| [Core Standard](HEART-Core-Standard-1.0.md), [Command Center](HEART-Command-Center-1.0.md), [Design Note 1](HEART-Design-Note-1-Brain-and-Heart.md) | Only for products with a HEART Core or an AI brain (Track 3). |
| [Signal Tables](HEART-Signal-Tables-1.0.md) | Only when you serve many signals as properties (Track 2). |
| [Part 8: Product Fit](HEART-Part-8-Product-Fit-1.0.md) | Profiles are for machines that move or act (Tracks 2 and 3). |
| [Security Rules Explained](HEART-Security-Rules-Explained-1.0.md) | About logins, approvals and MQTT (Track 2). |

---

## 5. Where to start: templates and simulators

### Templates

Every one of the 16 HEART Basic templates already does all of Track 1: Card, Pulse, the 30-second check of the main job, the `system.main-function-lost` alert, escalation, standard errors and the standard port. Download them from [heartcortex.ai/downloads](https://heartcortex.ai/downloads); `heart-templates/README.md` says how to choose.

| Your product | Template |
|---|---|
| An app or service on Linux, macOS or Windows | `python`, `javascript-node`, `go`, `rust`, `c-posix`, `java`, `php` or `ruby` |
| An embedded Linux board | `c-posix`, `go` or `rust` |
| A microcontroller with a serial port | `c-baremetal`, `micropython`, `arduino` or an assembly port (`asm-x86-64-linux`; `asm-arm-cortex-m` for Cortex-M3/M4/M7/M33; `asm-riscv32` for RV32IM chips such as the ESP32-C3), **plus** the `bridge`. `heart-templates/README.md` says which of these have been run on real hardware |
| A web page or a plug-in host | `wasm-wat` |
| Reporting to HEART Hub | `python` with `MONITOR = True`, or `esp32-full` with `HEART_MONITOR` |

### Simulators

Four simulators show **only** Track 1 behaviour: they watch, explain and tell a person, and refuse every change. Watch them live at [heartcortex.ai/monitor/demos](https://heartcortex.ai/monitor/demos).

| Simulator | What it shows |
|---|---|
| [Pacemaker](../../pacemakerSimulator/README.md) | Monitoring only. A patient's condition is not a device fault. |
| [3D printer](../../printer3dSimulator/README.md) | The firmware owns heating and thermal-runaway protection. |
| [Water pump station](../../pumpStationSimulator/README.md) | The PLC and its interlocks run the station. |
| [EV charger](../../evChargerSimulator/README.md) | The certified controller owns current and safety. When a car charges is private. |

---

## 6. The Part 9 tests that apply

These are the tests from [Part 9](HEART-Part-9-Testing-and-Certification-1.0.md), Section 6, for *HEART Basic · A1*. Weights: **critical** counts 5, **must** 3, **should** 1 (Part 9, Section 8.1). A failed critical test makes the product *non-conforming*: it makes no HEART claim and has no rating (Part 9, Section 8).

| Test | Weight | Applies to you when |
|---|---|---|
| `P2-AUTONOMY-DECLARED` | must | Always |
| `P2-A1-1`, `P2-A1-2`, `P2-A1-3`, `P2-A1-4` | must | Always (A1) |
| `P3-SCHEMA`, `P3-CARD`, `P3-FEATURE-SET`, `P3-CARD-PUBLIC-VIEW`, `P3-VERSION-HEADER` | must | Always |
| `P3-PULSE`, `P3-PULSE-PUBLIC-VIEW`, `P3-PULSE-SEQUENCE`, `P3-ARRHYTHMIAS` | must | Always |
| `P3-ERRORS`, `P3-ERROR-CODES`, `P3-UNKNOWN`, `P3-501` | must | Always |
| `P3-FAULT-CODES` | should | Always |
| `P4-DISCOVER`, `P4-RATE-LIMIT` | must | Always |
| `P4-PORT`, `P4-CACHE` | should | Always |
| `P4-TLS-SERVER` | must | It answers on a network address, not only on `127.0.0.1` |
| `P4-TLS-CLIENT` | must | It opens connections itself: a HEART Line bridge, or a HEART Hub link |
| `P4-LINE-BRIDGE` | must | It is a HEART Line bridge |
| `P4-OWNER-KEY` | must | It uses an owner key (Part 4, Section 6.6) |
| `P4-HUB-CLAIM` | critical | You run a monitor site (HEART Hub, Section 4) |
| `P4-HUB-REPORT`, `P4-HUB-PAGES` | critical | You run a monitor site (HEART Hub, Section 4) |
| `P4-HUB-HELLO`, `P4-HUB-LIGHT` | must | You run a monitor site (HEART Hub, Section 4) |
| `P4-HUB-APPROVAL` | critical | You run a monitor site that offers approvals |
| `P4-HUB-REQUEST` | critical | You run a monitor site that offers owner requests |
| `P4-HUB-MQTT` | must | You run a HEART Hub bridge, or your device reports through one |
| `P4-HUB-DEVICE` | must | It reports to a monitor site |
| `P5-FILTER`, `P5-UNCLASSIFIED` | must | Always |
| `P5-NEVER` | **critical** | Always |
| `P6-SURVIVE` | must | Always |
| `P9-DECLARATION`, `P9-TEST-MODE` | **critical** | Always |

That is up to 30 tests. Everything else in Part 9 is *not applicable* to a Track 1 product: write that on the test sheet, with the reason (Part 9, Section 5.1).

**A medical device** that claims the `medical` profile of Part 8 also passes these (HEART Medical Robots 1.1):

| Test | Weight | Applies to you when |
|---|---|---|
| `P8-MED-SURVIVE`, `P8-MED-LAST-WORD` | **critical** | You claim `medical` or `medical-robot` |
| `P8-MED-ALL-AI-CUT` | **critical** | You claim `medical` or `medical-robot` and have any AI function |
| `P8-MED-MONITOR-ONLY` | **critical** | You claim `medical` |
| `P8-MED-THERAPY` | **critical** | Your `card.medical.lifeSustaining` is true |
| `P8-MED-NOT-FAULT`, `P8-MED-PHI` | must | You claim `medical` or `medical-robot` |
| `P8-MED-PROFILE` | must | Your Card has a `medical` block |
| `P8-MED-CONSENT` | must | You claim `medical` or `medical-robot` and send data to a model provider |

---

## 7. You are done when

- [ ] `GET /.well-known/heart-card.json` answers on port 43278 (or the port in its Card's `endpoints.api`) with no login, and the Card says `"featureSet": "basic"` and `"autonomy": {"level": 1}`.
- [ ] Breaking the main job on purpose changes the Pulse and raises an alert with a standard fault code, within the time on your test sheet, **with the internet cut off**.
- [ ] The alert explains in plain language what happened and what it means for the main job (see HC 2.4(4)).
- [ ] A person is told by the route the owner set, and a message held back while offline is delivered when the network returns.
- [ ] No caller receives a field above its clearance (see HC 5.4.1(1)), and nothing `never-share` ever appears in a message.
- [ ] Killing the HEART leaves the product working normally and safely.
- [ ] Every test in Section 6 passes, or is *not applicable* with a reason (see HC 9.8(3) and HC 9.8.1(3) for what a claim needs). You have a HEART-Rating with its metrics version, and a Declaration (Part 9, Section 7).

You can now say: **HEART Basic · A1 · self-tested**. Stop here, unless people need to log in to, change or approve things on your product. Then go on to [Track 2](HEART-Track-2.md).
