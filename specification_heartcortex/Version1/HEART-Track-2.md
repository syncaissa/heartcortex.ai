# HEART-CORTEX Track 2

**For products that people log in to, change, update, approve and connect: what to read, what to skip, and when you are done**

**Read first:** [Track 1](HEART-Track-1.md), all of it. This page lists only what Track 2 adds.
**Next track:** [Track 3](HEART-Track-3.md).

> **Status:** HEART-CORTEX 1.0 Candidate. Informative: this reading guide adds no requirements. The rules are in the normative documents it points to ([Start Here](HEART-Start-Here.md), "The normative document set"). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

---

## In one minute

Track 2 is a HEART that **people can reach, trust and change**: callers log in, the product proves who it is, it keeps a history, tells other systems when things change and proves what data it sent. A **person** starts every change, and a risky one needs proof that the person is there. Feature Set `connected`; Autonomy Level A1, or A2 "Explains". Reading: 1 hour 30 minutes to 2 hours more than Track 1. Claim when done: for example *HEART Connected · A2 · self-tested*.

As soon as a rule, another system or an AI starts a change, even one a person then approves, you are on Track 3.

---

## 1. Who it is for

Devices with an owner's app; products that are updated, restarted or approved from afar; products that explain their faults (A2); Gateways and fleets of MQTT or HEART Line devices; connected software with history and webhooks. [Start Here](HEART-Start-Here.md), "Find your track", has the examples. **A `basic` product with a module that changes things** (`lifecycle`, writable `properties`) also reads this track.

---

## 2. What you will build

Everything in Track 1, plus: logins bound to the caller's key, with scopes and clearance; a device identity key and a signed Card; the full Card; Rhythm history with paging and resumable streams; the inbox, signed webhooks and Ask; Receipts; the optional modules you choose; a person's changes through the gate (`destructive` and `physical` need proof of presence); remote approval through HEART Hub; and, if you claim A2, cause, confidence and evidence on every alert. Optional connections: the Gateway, Unix sockets, MQTT with signed commands. The reading list below gives where each is defined.

You will **not** build Actions that a rule, another system or an AI starts, the autonomy ceiling, the stop control, Playbooks, an AI brain or fleet commands (Track 3).

---

## 3. What to read, in order

Read [Track 1](HEART-Track-1.md), Section 3, first. Then:

| # | Document | Read these sections | Time | Why |
|---|---|---|---|---|
| 1 | [Part 4: Connections](HEART-Part-4-Connections-1.0.md) | Sections 6 (6.1 to 6.4) and 7 (7.2 to 7.4) | 10 min | Logins, scopes, clearance, bound tokens, AI agents, identity keys and the signed Card. **The heart of this track.** |
| 2 | [Part 1: Basics](HEART-Part-1-Basics-1.0.md) | Section 8 | 2 min | The six things anyone can do with a system: discover, read, write, invoke, observe, transfer |
| 3 | [Part 3: Information Model](HEART-Part-3-Information-Model-1.0.md) | Sections 3.3, 3.7, 5.8, 8, 10 and 11 | 12 min | Rhythm, Receipts, the modules, and how to add fault codes and names |
| 4 | [Part 4: Connections](HEART-Part-4-Connections-1.0.md) | Sections 3.4, 4.4, 4.5 and 8 (8.1, 8.2) | 5 min | Finding systems on a local network, paging, live streams, the inbox and webhooks |
| 5 | [API Standard](HEART-API-Standard-1.0.md) | Sections 4.5 and 7.1; Section 13.1, **only the modules you offer**; Section 13.2, rules 1 to 9 | 15 min | Receipts and Ask (not yet in a part), and the exact operations, risks and rules of each module |
| 6 | [Part 6: Human Control and Safety](HEART-Part-6-Human-Control-and-Safety-1.0.md) | Sections 2.1, 2.2, 2.3 (for now, the `human` column), 2.4 and 3 (3.1 to 3.4) | 12 min | Every change has a risk, and a person's risky change needs proof of presence. Read 3.2 slowly. |
| 7 | [Part 2: Autonomy Levels](HEART-Part-2-Autonomy-Levels-1.0.md) | Sections 7 and 9 (the A1 and A2 rows) | 7 min | Promised and current level, and how A1 and A2 are tested. **Only if you claim A2**, also re-read "A2: Explains" in Section 4. |
| 8 | [HEART Hub](HEART-Monitor-1.0.md) | Sections 7.1 and 11, **only if the owner approves through a monitor site**; Section 9 to run your own | 8 min | The `remote-site` approval, why it is weaker than a passkey, and the threats |
| 9 | [Part 6: Human Control and Safety](HEART-Part-6-Human-Control-and-Safety-1.0.md) | Section 10 | 3 min | The threat list: what attackers will try |
| 10 | [Security Rules Explained](HEART-Security-Rules-Explained-1.0.md) | "In one minute", "How to read this", S3, S4, S5 and S6 | 10 min | Why tokens are bound, why devices have keys, why MQTT commands are signed, and why Receipts use salts |
| 11 | [Part 4: Connections](HEART-Part-4-Connections-1.0.md) | **Only the ones you use:** Section 9 (the Gateway, 6 min), 10 (Unix sockets, 1 min), 11 (MQTT, 3 min) | up to 10 min | How many systems share one address, and how commands travel safely on a broker |
| 12 | [Signal Tables](HEART-Signal-Tables-1.0.md) | "In one minute", Sections 1 to 4, **only if you serve many signals** (Modbus, CAN, firmware variables) | 8 min | Declare every signal once, with its privacy level, and have a person check it |
| 12a | [Part 8: Product Fit](HEART-Part-8-Product-Fit-1.0.md) | "In one minute" and Section 3, **only if a Part 8 profile covers your kind of product** | 3 min | How to claim a profile in `card.profiles`, and what claiming it commits you to |
| 12b | [AI Judgement and People](HEART-AI-Judgement-and-People-1.1.md) | Section 6, **only if your product is used by children, by people who decide with support, or by people who approve with assistive technology** | 8 min | Care status on a login, who may approve for a child or an assisted person, and approval that is accessible and never weaker |
| 12c | [Model Lifecycle](HEART-Model-Lifecycle-1.1.md) | "In one minute" and Section 8, **only if your product has an AI model** | 9 min | What resale, a new owner and the end of life do to the AI, and the decommissioning record |
| 13 | [Part 9: Testing and Certification](HEART-Part-9-Testing-and-Certification-1.0.md) | Sections 6.3, 6.4, 6.7 and 10 | 8 min | The connection, privacy and security tests, and when to test again |
| 14 | One guide close to your product | All | 25 min | [Dog tracking collar](../../guides/Dog-Tracking-Collar.md) (private location, changes that run at once and changes that wait) or [smart thermostat](../../guides/Thermostat.md) (every change is physical and waits for a person) |

**Total:** about 1 hour 30 minutes on top of Track 1 without the optional items (8, 11, 12 and 12a) and the guide; about 2 hours with them. Items 12b and 12c are only for the products they name.

### If your product calls an AI model only to explain its alerts

An AI that only **explains** is allowed below A3, with no Command Center (Part 2, Section 5, Rule 7). Add these:

| # | Document | Read these sections | Time |
|---|---|---|---|
| 15 | [API Standard](HEART-API-Standard-1.0.md) | Sections 4.4, 7.2 and 7.3 | 3 min |
| 16 | [Part 6: Human Control and Safety](HEART-Part-6-Human-Control-and-Safety-1.0.md) | Sections 5.1 to 5.4 | 3 min |
| 17 | [AI Inputs](HEART-AI-Inputs-1.1.md) | "In one minute" and Sections 2, 3 and 5, **only if the model is shown camera, microphone or radio content** | 14 min |

Then the tests `P5-AI` and `P6-INJECT` in Section 6 below apply to you, and with item 17 the `SEC-INPUT-` tests for model inputs. An AI that **proposes fixes** is Track 3.

---

## 4. What you can skip, and why

| Skip | Why |
|---|---|
| Part 1, Section 9 | Custom commands are run as Actions, which are Full (Track 3). |
| Part 2, A3 to A5, Rules 1, 3, 5 and 7, Sections 6 and 10 | They are about a system that starts actions itself. |
| Part 3, Sections 3.5, 3.6 and 6 | Invoking capabilities and following Actions are Full. You may *list* capabilities at Connected, but not invoke them. |
| Part 6, the `rule`, `ai` and `peer` columns of Section 2.3, and Sections 4 and 6 to 9.1 | No rule, AI or other system starts changes on your product, so there are no standing orders, no autonomy ceiling and nothing to stop. Section 9 you read in Track 1. |
| API Standard, Sections 6.2 to 6.4, 7.4, 13.2 rules 10 to 12, 13.3, 13.4 and 14 | Capabilities, the approval endpoint, the brain lease, autonomy control, fleets and custom commands are Track 3. |
| API Standard, Sections 3, 5, 8 to 10 | Parts 3 and 4 explain the same ground in plain words. Read these sections when you need the exact rule: the API Standard's section-status table says which text is normative. |
| Security Rules Explained, S1 and S2 | They are about approvals and standing orders, which are Track 3. |
| [Core Standard](HEART-Core-Standard-1.0.md), [Command Center](HEART-Command-Center-1.0.md), [Design Note 1](HEART-Design-Note-1-Brain-and-Heart.md) | Only for a HEART Core or an AI brain that proposes (Track 3). |

---

## 5. Where to start: templates and simulators

### Templates

**The templates stop at HEART Basic**: no logins, no filtering above `public`, no approvals (`README.md` in the [templates download](https://heartcortex.ai/downloads), Section 2). For the whole Connected Feature Set, start from the reference implementation, [HEART Core in Rust](../../heart-core-rs/README.md), and claim only what you have tested. Pieces the templates do give, each off by default:

| Template | Track 2 piece |
|---|---|
| `python` | HEART Hub reporting (`MONITOR`), owner approval on the site (`MONITOR_APPROVALS`), `restart` and `shutdown` (`LIFECYCLE`) |
| `javascript-node` | `restart` and `shutdown`; a force restart and a shutdown always get `403 presence-required` |
| `esp32-full` | An HTTPS server, signals from a signal table, physical commands only after a press of the device's button, `restart`, deep `sleep`, Monitor approvals |
| `bridge` | Pushing HEART Line devices to a HEART Gateway |

### Simulators

| Simulator | What it shows |
|---|---|
| [Dog tracking collar](../../dogCollarSimulator/README.md) | Location stays `private`. Lost mode runs at once with the owner's key; the LED and buzzer act on a living animal, so they wait for proof of presence. |
| [Smart thermostat](../../thermostatSimulator/README.md) | Every change is physical and waits for a press of the thermostat's own button; its mock AI's suggestions preview A3. |

Both claim *HEART Basic · A1* in their Card, because they are not rated Connected implementations.

---

## 6. The Part 9 tests that apply

All the Track 1 tests in [Track 1, Section 6](HEART-Track-1.md), plus these. Weights: **critical** 5, **must** 3, **should** 1. A failed critical test makes the product *non-conforming*: it makes no HEART claim and has no rating (Part 9, Section 8).

| Test | Weight | Applies to you when |
|---|---|---|
| `P2-A2-1`, `P2-A2-2` | must | You claim A2 |
| `P4-AUTH-REQUIRED`, `P4-TOKEN-ACCEPTED` | must | Connected |
| `P4-STREAM`, `P4-GAP`, `P4-WEBHOOK` | must | Connected |
| `P4-ACTION-STAGES` | must | It creates Actions (any module that changes something) |
| `P4-VERSION-CLIENT` | must | It acts as a client (a Gateway, a peer, a Hub link, an app or an agent) and relies on a behaviour introduced in 1.1 (Part 4, HC 4.4.1(3)) |
| `P5-RECEIPT` | must | Connected |
| `SEC-01-HEADER-FORGERY`, `SEC-02-TOKEN-AUDIENCE`, `SEC-03-TOKEN-EXPIRED`, `SEC-08-SIGNED-CARD` | **critical** | Connected |
| `SEC-04-TOKEN-BINDING` | **critical** | Connected, over a network |
| `SEC-09-RECEIPT-COMMITMENT` | must | Connected |
| `P4-GATEWAY-JOIN`, `P3-FLATLINE-RECEIPT` | must | It is a HEART Gateway |
| `P4-GATEWAY-HEADER-AGE` | **critical** | It is routed behind a Gateway over a network link |
| `P4-GATEWAY-CHANNEL` | **critical** | It is pushed and keeps a command channel to its Gateway |
| `P4-ACCESS-GRANT` | **critical** | It has the `access` module |
| `P6-OWNERSHIP`, `P4-CLAIM-PAKE`, `P3-CLAIM-OWNED` | **critical** | It has the `provisioning` module |
| `SEC-10-MQTT-COMMANDS` | **critical** | It uses the MQTT binding |
| `SEC-11-SOCKET-PEER` | must | It uses the Unix-socket binding |
| `P4-LIFE-REACH`, `P6-MAINT-EXPIRY`, `P6-MAINT-QUIET` | must | It has the `lifecycle` module |
| `P6-MUTE` | must | It has the `mutes` module |
| `P6-UPDATE-POLICY`, `P3-UPDATE-SIGNED` | **critical** | It has the `software` module |
| `P3-AUDIT-CHAIN` | must | It has the `security` module |
| `P6-MOVE-HUB` | **critical** | It has the `monitoring` module |
| `P3-SERVICE-RECORD` | must | It has the `inventory` module and keeps calibration dates |
| `P6-START-AGAIN` | must | It has the `control` module, even the small one below Full |
| `P6-LIFE-FORCE` | **critical** | It has the `lifecycle` module |
| `P6-LIFE-NOWAKE` | **critical** | It has the `lifecycle` module and nothing can wake it remotely |
| `P6-REMOTE-SITE` | **critical** | It accepts approvals from a monitor site (`remote-site`) |
| `P5-AI` | must | It calls an AI model (to explain) |
| `P6-AI-DAY` | must | It has the `ai` module |
| `P6-INJECT` | **critical** | It uses an AI model |
| `P8-SIGNAL-DECLARED`, `P8-SIGNAL-REVIEWED`, `P8-SIGNAL-PERSONAL`, `P8-SIGNAL-BUDGET` | must | It loads a signal table ([Signal Tables](HEART-Signal-Tables-1.0.md)) |
| `P8-SIGNAL-SAFETY` | **critical** | It loads a signal table |
| `P8-SIGNAL-QUIET` | must | It loads a signal table and reads a controller's bus or memory |
| `P6-JUDGE-CHILD` | **critical** | It serves people whose login has `heart_care: child`, or its Card lists `children` |
| `P6-JUDGE-ASSISTED` | must | It serves people whose login has `heart_care: assisted` |
| `P6-JUDGE-ACCESSIBLE` | must | You claim AI Judgement and People, or it has care statuses |
| `SEC-INPUT-PROVENANCE`, `SEC-INPUT-WORLD-TEXT` | **critical** | It sends content from an input to an AI model (AI Inputs class "Model inputs") |
| `SEC-INPUT-NOT-PRESENCE` | **critical** | It sends content from an input to an AI model, or it has any voice or face feature |
| `SEC-INPUT-AMBIENT-AUDIO` | **critical** | It takes spoken requests, or sends microphone content to an AI model |
| `SEC-INPUT-DECLARED`, `SEC-INPUT-EVIDENCE` | must | It sends content from an input to an AI model |
| `P9-LIFE-TRANSFER` | **critical** | It has the `provisioning` module and an AI model |
| `P9-LIFE-DECOM-RECORD` | must | It has the `lifecycle` module and offers `decommission` |

`P4-TLS-CLIENT` from Track 1 now almost always applies: a Gateway link, a webhook sender and a monitor link all open connections.

---

## 7. You are done when

- [ ] Everything on the [Track 1](HEART-Track-1.md) finish line is still true.
- [ ] Without a token, `GET /heart/v1/rhythm` is refused. With a correct, key-bound token for **this** system it answers. An expired token, a token for another system and a copied token without its key are all refused.
- [ ] Every Card you serve carries a valid signature by the product's own identity key, and the private key never leaves the product.
- [ ] A live Rhythm stream that drops and reconnects with `Last-Event-ID` loses and repeats nothing; webhooks are signed, and private addresses are refused as sinks unless the owner allows them (see HC 4.8.2(5)).
- [ ] Every transfer that needs a Receipt has one (see HC 5.4.5(4)), and its salted commitment matches what was sent.
- [ ] Every change you offer has a risk. A person's `write` runs. A person's `destructive` or `physical` change without proof of presence waits for another person's approval, or is refused (see HC 6.3.6(3)(a)).
- [ ] If you claim A2: the right cause often enough (see HC 2.4(7)(a): at least 46 of 50 faults), never a wrong cause with `high` confidence, and evidence that points to real Rhythm events.
- [ ] Every test in Section 6 that applies passes (see HC 9.8(3) and HC 9.8.1(3) for what a claim needs). You have a HEART-Rating and a Declaration.

You can now say, for example: **HEART Connected · A2 · self-tested**. Stop here, unless a rule, another system or an AI should start changes on your product, or it moves in the physical world. Then go on to [Track 3](HEART-Track-3.md).
