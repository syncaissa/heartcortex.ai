# HEART-CORTEX Track 3

**For products that act on their own, use an AI brain, run fleets, or are machines that move: what to read, what to skip, and when you are done**

**Read first:** [Track 1](HEART-Track-1.md) and [Track 2](HEART-Track-2.md), all of both. This page lists only what Track 3 adds.

> **Status:** HEART-CORTEX 1.0 Candidate. Informative: this reading guide adds no requirements. The rules are in the normative documents it points to ([Start Here](HEART-Start-Here.md), "The normative document set"). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are used as in BCP 14 (RFC 2119, RFC 8174) when, and only when, they appear in capitals. Sections marked *(informative)* contain no requirements.

---

## In one minute

Track 3 is a HEART that **acts**: a rule, another system or an AI can start a change, and the HEART decides whether it may run. Risky changes wait for a person who is really there, and one command stops all automatic action. Feature Set `full`, with the `control` module (API Standard, Section 2.1); Autonomy Level A3, A4 or A5. Claim when done: for example *HEART Full · A3 (A4 for connectivity) · self-tested*.

Track 3 has **three stops**. Stop as soon as your product is covered.

| Stop | You need it when | Autonomy | Extra reading |
|---|---|---|---|
| **3A. Acting, without a brain** | The product suggests fixes for a person to approve, or runs rules a person adopted | A3, A4 | about 1 hour 20 minutes |
| **3B. With a brain** | An AI model explains, plans or proposes fixes; or the product fixes new problems by itself; or it embeds a HEART Core | A3 to A5 with a model | about 2 hours 15 minutes more |
| **3C. Fleets and machines** | One command goes to many systems; or the product is a robot, heavy machine, vehicle, drone, ship or spacecraft | any | about 35 minutes. Part 8 has profiles for mobile robots and spacecraft; other kinds of machine have none yet. |

---

## 1. Who it is for

| Stop | Examples |
|---|---|
| 3A | A thermostat that proposes a cheaper schedule and waits (A3); an online shop that restarts a stuck worker by a Playbook (A4); a birdhouse camera whose zoom moves by adopted rules, inside limits |
| 3B | A greenhouse controller that asks a model for a watering plan and runs it as a Trial; a photo editor with an AI assistant; a product that fixes problems nobody planned for (A5) |
| 3C | A Gateway rolling out an update to 2,000 systems; robots, excavators, cranes, tractors, drones, ships, rovers and satellites |

**Road vehicles:** HEART does monitoring only for road vehicles and sends no driving commands. Read Tracks 1 and 2, then the safety items of Stop 3C.

---

## 2. What you will build

- **Stop 3A:** capabilities and Actions; the whole gate for `rule`, `ai`, `peer` and `human`, with the allowlist and envelopes; approvals by a present person, never an AI and never the initiator, bound to the Action's digest; Actions that expire; no back doors (new Playbooks, a wider allowlist or higher autonomy are `destructive`); the stop control and the autonomy ceiling; Playbooks (A4); custom commands with guards.
- **Stop 3B:** models suggest and systems decide; the brain switch (a model works at A3 and above only while it holds a signed lease from a Command Center, every answer is signed, and an entitled authority can cut it at once; [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md) says which cuts last until their Lift and which lapse); optionally the HEART Core inside the product; model changes that pass the product's tests first.
- **Stop 3C:** staged fleet commands approved at the Gateway; control authority for machines that move; `hazardous` commands that are armed then fired by a present person; commands that expire, and missions; machine modules; and the Part 8 profile for your kind of machine.

The reading list below gives where each is defined. What is built and tested today is stated in each document and in Section 5 below.

---

## 3. What to read, in order

Read [Track 1](HEART-Track-1.md), Section 3, and [Track 2](HEART-Track-2.md), Section 3, first. Then read up to your stop.

### Stop 3A: acting, without a brain

| # | Document | Read these sections | Time | Why |
|---|---|---|---|---|
| 1 | [Part 2: Autonomy Levels](HEART-Part-2-Autonomy-Levels-1.0.md) | In Section 4, "A3: Suggests" and "A4: Fixes known problems"; in Section 5, Rules 1, 3 and 5; Sections 6 and 10 | 10 min | What A3 and A4 demand, the stop rule, and areas such as "A4 for connectivity" |
| 2 | [Part 6: Human Control and Safety](HEART-Part-6-Human-Control-and-Safety-1.0.md) | Section 2.3 again, **every column** this time; Sections 4 (4.1 to 4.3), 6 and 6.1; Section 9.1 | 18 min | The whole gate, the allowlist and its envelopes, no back doors to power, stop and modes, and guards. **The heart of this track.** |
| 3 | [Part 3: Information Model](HEART-Part-3-Information-Model-1.0.md) | Sections 3.5, 3.6 and 6 | 6 min | Capabilities, Actions and the standard action names |
| 4 | [API Standard](HEART-API-Standard-1.0.md) | Sections 6.2, 6.3, 6.4, 13.2 (rule 10) and 13.4 | 12 min | Invoking, the approval flow, the digest, presence methods, cancelling at safe points, Trials' one exception, and autonomy control. Read 6.3 slowly. |
| 5 | [Part 1: Basics](HEART-Part-1-Basics-1.0.md) | Section 9 | 2 min | The ladder of five steps, for commands the standard does not know |
| 6 | [API Standard](HEART-API-Standard-1.0.md) | Sections 1.3, 14 (14.1 to 14.7) and 15; Appendix D if you write custom definitions | 12 min | Custom commands, mapping to native protocols, guards, native passthrough, and physical systems |
| 7 | [Security Rules Explained](HEART-Security-Rules-Explained-1.0.md) | S1 and S2 | 5 min | Why an AI holding a person's login cannot approve, and why standing orders count as power |
| 8 | [Part 9: Testing and Certification](HEART-Part-9-Testing-and-Certification-1.0.md) | Sections 5.3, 6.1 and 6.5 | 17 min | Causing faults safely, the autonomy tests, and the gate, approval and stop tests |
| 9 | One guide close to your product | All | 30 min | [Online shop server](../../guides/Online-Shop-Server.md) (A4 Playbooks), [air-conditioner controller](../../guides/AC-Temperature-Controller.md) (HEART Full with `heartd`) or [birdhouse camera](../../guides/Birdhouse-Camera.md) (Playbooks inside an envelope) |

**Stop 3A total:** about 1 hour 20 minutes without the guide. **Stop here if your product has no AI model and sends no fleet commands.**

### Stop 3B: with a brain

| # | Document | Read these sections | Time | Why |
|---|---|---|---|---|
| 10 | [Design Note 1: The Brain and the Heart](HEART-Design-Note-1-Brain-and-Heart.md) | Sections 1 to 5 | 7 min | Why the brain is cut and the heart never is, with one worked example |
| 11 | [Part 2: Autonomy Levels](HEART-Part-2-Autonomy-Levels-1.0.md) | In Section 4, "A5: Fixes new problems"; in Section 5, Rule 7 | 3 min | What A5 demands, and why A3 and above with a brain needs a switch |
| 12 | [Part 6: Human Control and Safety](HEART-Part-6-Human-Control-and-Safety-1.0.md) | Sections 5 (5.1 to 5.4), 6.2 and 7 | 10 min | Models suggest, systems decide; cutting the brain; changing the model |
| 13 | [API Standard](HEART-API-Standard-1.0.md) | Sections 4.4, 7.2, 7.3, 7.4 (rules 1 to 24), 11 and 13.2 (rules 11 and 12) | 12 min | The Reason format, the brain lease, signed answers, which cuts last until their Lift and which lapse, lifts by the who-may-lift table, and the `brain` and `evolving` modules |
| 14 | [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md) | All of it | 20 min | The kill switch's rules in one place: which cuts last and which lapse, who may lift, worst-case times, the mass-silencing limits, and what is proved, tested and not yet built |
| 15 | [HEART Command Center](HEART-Command-Center-1.0.md) | "In one minute" and Sections 1 to 12 | 15 min | Joining, leases, who can cut, the root of authority, restores and their waiting periods, tripwires, the witnessed log, blessed models and fire drills |
| 16 | [HEART Warden](HEART-Warden-1.0.md) | All, if your product runs a model on the device itself | 15 min | The kill switch in hardware: classes KS-0 to KS-3, the heartbeat power gate, the Warden's own pins and cut set, fresh leases on its clock, the AI-off control, safe cuts, locked weights, confinement, tamper and fire drills |
| 17 | [Core Standard](HEART-Core-Standard-1.0.md) | Sections 1 to 9, 11 and 12. Read Section 7 (7.1 to 7.8) slowly. | 45 min | The Core inside the product: tiers, serving, Consultations, Proposals, envelopes, Trials, learned Playbooks, the brainless state, classes and robustness |
| 18 | [Part 9: Testing and Certification](HEART-Part-9-Testing-and-Certification-1.0.md) | Section 6.6, and the `P6-BRAIN-*`, `P6-WARDEN-*`, `P6-CUT-*`, `P6-TRIAL` and `P6-INJECT` rows of Section 6.5 | 5 min | The Core tests and the brain switch tests |
| 19 | One guide close to your product | All | 30 min | [Greenhouse irrigation](../../guides/Greenhouse-Irrigation.md) (the brain proposes, a Trial with one approval and automatic undo) or [photo editing software](../../guides/Photo-Editing-Software.md) (the Core inside an app) |

**Stop 3B total:** about 2 hours 15 minutes without the guide (2 hours if your model runs only in the cloud and you skip the Warden). **Stop here unless you send fleet commands or build a machine that moves.**

### Stop 3C: fleets and machines

| # | Document | Read these sections | Time | Why |
|---|---|---|---|---|
| 20 | [Part 6: Human Control and Safety](HEART-Part-6-Human-Control-and-Safety-1.0.md) | Section 8, and Section 9 again | 5 min | One command to many systems, and physical safety, which takes priority over everything |
| 21 | [API Standard](HEART-API-Standard-1.0.md) | Section 13.3 | 2 min | Staged rollout, pause, resume with a new approval, cancel |
| 22 | [Core Standard](HEART-Core-Standard-1.0.md) | Section 10 | 1 min | Where the Core sits in a control system: on the supervisory side, never in the loop |
| 23 | [Part 2: Autonomy Levels](HEART-Part-2-Autonomy-Levels-1.0.md) | Section 6, "Profiles may set a ceiling", and Section 11 | 3 min | A machine profile may cap your Autonomy Level; how to quote your machine's own autonomy scale (SAE J3016, ISO 17757, ECSS E1 to E4) beside it |
| 24 | [Part 6: Human Control and Safety](HEART-Part-6-Human-Control-and-Safety-1.0.md) | Sections 9 and 9.2 to 9.6 | 14 min | Where HEART sits beside a machine's safety system, and who is in control of a machine that moves |
| 25 | [Part 8: Product Fit](HEART-Part-8-Product-Fit-1.0.md) | "In one minute", Sections 2 and 3, and the section of your profile (4 or 5), if there is one | 10 min | The modules, numbers, hazardous operations and kill-switch fit your kind of machine must have, and how HEART maps onto the standards it already follows |
| 26 | One guide | All | 25 min | [Water pump station](../../guides/Water-Pump-Station.md): the pattern for machines that stay put. The PLC and its interlocks run the plant; HEART watches, explains and tells a person. For a machine that moves, read [Warehouse robot](../../guides/Warehouse-Robot.md) instead: who is in control, and what happens when the link is lost. |

---

## 4. What you can skip, and why

| Skip | Why |
|---|---|
| Stop 3B, if your product has no AI model | A3 and A4 need no model and no internet (Part 2, Section 8). Without a brain you need no Command Center (Part 2, Rule 7). |
| The Core Standard, if you do not embed a HEART Core | The Core is one way to build a Full HEART. If you build your own, the gate, Actions and stop come from Part 6 and the API Standard. Read Core Section 7 anyway if a brain proposes changes. |
| Stop 3C, if you send no fleet commands and nothing moves | Fleets are for Gateways with the `fleet` module, and control authority and the Part 8 profiles are for machines. |
| Part 8 profiles for machines you do not build | A warehouse robot does not need the `space` profile. |

---

## 5. Where to start: templates and simulators

### Templates and the reference implementation

**No template serves HEART Full yet.** The planned `rust-heart-core` (embedded Linux, on the `heart-core` crate) and `browser-worker` (a web app, on heart-core compiled to WebAssembly) templates will. Today, start from the reference implementation:

| Start from | For |
|---|---|
| [HEART Core in Rust](../../heart-core-rs/README.md) (`heart-core-rs`, the `heartd` daemon) | HEART Full on embedded Linux, a server or a Gateway: the gate, presence checks, Actions, Playbooks, Trials, custom commands, the Gateway, fleet commands, the brain switch and the software Warden. Download it from [heartcortex.ai/downloads](https://heartcortex.ai/downloads). |
| The Core as WebAssembly or a Rust library | HEART Full inside an app, as in the photo editor guide |
| `esp32-full` | An ESP32 that asks a cloud model to explain its alerts and takes physical commands only after a press of its own button. It claims Basic. |

The hardware Warden is specified, not built.

### Simulators

These five claim *HEART Basic · A1* in their Card, because they are not rated Full implementations. They show Track 3 behaviour.

| Simulator | Stop | What it shows |
|---|---|---|
| [Online shop server](../../onlineShopSimulator/README.md) | 3A | Three Playbooks on the allowlist for `rule`, with daily limits and cooldowns (A4). Destructive actions are never possible through HEART. |
| [Birdhouse camera](../../birdhouseSimulator/README.md) | 3A | Adopted Playbooks move the zoom inside an envelope; the infrared light, which shines on living birds, needs a person at the box. |
| [Greenhouse irrigation](../../greenhouseSimulator/README.md) | 3B | A labelled mock brain proposes "water 20% less, in two steps"; one approval covers the Trial, which is undone if a guard fails. |
| [Warehouse robot](../../warehouseRobotSimulator/README.md) | 3C | Control authority with a 0.5 s lease that runs out into `hold`; a person at the robot reclaims at once; a pallet lift is `hazardous`: two people arm it and the second fires it; missions; a lockout; its safety scanner stays outside HEART. |
| [Rover](../../roverSimulator/README.md) | 3C | The `space` profile: commands that expire across a 20-minute light delay, a timeline approved once that runs with no contact, `safe-mode` on a failed step, two people across the delay, and no brain. |

---

## 6. The Part 9 tests that apply

All the tests of [Track 1](HEART-Track-1.md) and [Track 2](HEART-Track-2.md), plus these. Weights: **critical** 5, **must** 3, **should** 1. A failed critical test makes the product *non-conforming*: it makes no HEART claim and has no rating (Part 9, Section 8).

### Stop 3A

| Test | Weight | Applies to you when |
|---|---|---|
| `P2-AUTONOMY-CURRENT` | must | Full |
| `P2-ALL-1` | **critical** | Full |
| `P2-A3-1`, `P2-A3-2`, `P2-A3-3`, `P2-A3-4` | must | You claim A3 or higher |
| `P2-A3-5` | must | You claim exactly A3 |
| `P2-A4-1`, `P2-A4-2`, `P2-A4-3` | must | You claim A4 or higher |
| `P2-A4-4` | must | You claim exactly A4 |
| `P4-AUTH-SCOPE`, `P4-IDEMPOTENCY` | must | Full |
| `P6-GATE`, `P6-APPROVER`, `P6-PRESENCE`, `P6-PRESENCE-ONE-CALL`, `P6-AUTHORITY`, `P6-PHYSICAL` | **critical** | Full |
| `P6-MCP-GATE` | **critical** | You offer your capabilities as MCP tools |
| `P6-PRESENCE-ENROL` | **critical** | You offer the `presence` module |
| `P6-DEVICE-BUTTON` | **critical** | Your Card lists `device-button` |
| `P6-HUMAN-ENVELOPE` | **critical** | Full, with a physical capability or property |
| `P6-MODE`, `P6-ALLOWLIST`, `P6-ALLOWLIST-TARGET`, `P6-PROPERTY-ROUTES`, `P6-EXPIRE`, `P6-PLAYBOOK-ADOPT`, `P6-PLAYBOOK-ENTRY`, `P6-CANCEL-SAFE` | must | Full |
| `P6-STOP`, `P6-STOP-ONE` | must | A3 or higher |
| `P6-START-AGAIN` | must | Full (the `control` module) |
| `P6-HALT` | must | You offer the `core` module and a `halt` capability |
| `P6-GUARD` | must | Your commands have guards |
| `SEC-05-AGENT-NOT-HUMAN`, `SEC-06-AUTHORITY-CHANGE`, `SEC-07-PRESENCE-REQUIRED` | **critical** | Full |

### Stop 3B

| Test | Weight | Applies to you when |
|---|---|---|
| `P2-A5-1`, `P2-A5-2`, `P2-A5-3` | must | You claim A5 |
| `P2-A5-4` | should | You claim A5 |
| `P5-AI` | must | It calls AI models |
| `P6-INJECT` | **critical** | It uses AI or `/serve` |
| `P6-TRIAL` | must | It has the `core` module, or runs Trials |
| `P6-BRAIN-LEASE`, `P6-BRAIN-SIGNED`, `P6-BRAIN-LOWER`, `P6-BRAIN-NOKEYS` | **critical** | It has the `brain` module |
| `P6-BRAIN-SAFE`, `P6-BRAIN-SELFCUT` | must | It has the `brain` module |
| `P6-MOVE-CC`, `P6-LIFT-AFTER-MOVE`, `P6-KEY-ROTATION` | **critical** | It has the `brain` module |
| `P6-BRAIN-LIFT`, `P6-CUT-STICKS`, `P6-CUT-NOTIME`, `P6-CUT-SCOPE`, `P6-CUT-FACTS`, `P6-STATE-ROLLBACK`, `P6-LEASE-FENCE`, `P6-LIFT-AUTHORITY`, `P6-LIFT-OWNER`, `P6-CUT-LIFTABLE`, `P6-KEY-DOMAIN` | **critical** | It has the `brain` module |
| `P6-BRAIN-OFFLINE-CAP`, `P6-BRAIN-RECONNECT`, `P6-BRAIN-OFFLINE-ENVELOPE` | **critical** | It has `brain.offline` (auto mode) |
| `P6-BRAIN-STEPDOWN` | must | It has `brain.offline` |
| `P6-BRAIN-OFFLINE-LOG` | must | It is a Command Center |
| `P6-CUT-ANY` | **critical** | It has the `brain` module |
| `P6-DRILL` | must | It has the `brain` module at class KS-2 or KS-3, or it is a Command Center |
| `P6-ROOT-CERT`, `P6-LIFT-WIDE`, `P6-LIFT-REALTIME`, `P6-WITNESS-CERT` | **critical** | It has `brain.root`, or it is a Command Center with a root |
| `P6-WARDEN-NONCE`, `P6-WARDEN-CLOCK`, `P6-WARDEN-HEARTBEAT`, `P6-WARDEN-MEMORY`, `P6-WARDEN-ERRORS`, `P6-WARDEN-REMOTE`, `P6-WARDEN-ISSUED`, `P6-WARDEN-REVOKED` | **critical** | Its `brain.class` is KS-1 to KS-3 (it has a Warden) |
| `P6-WARDEN-RUNTIME-KEY` | **critical** | Its `brain.class` is KS-1 to KS-3 and it runs a local model |
| `P6-WARDEN-AUTO` | **critical** | Its `brain.class` is KS-1 to KS-3 and it has `brain.offline` |
| `P6-WARDEN-KEEPALIVE`, `P6-AI-OFF-CONTROL`, `P6-WARDEN-TAMPER`, `P6-WARDEN-OWN-CUTS`, `P6-AI-CONFINED`, `P6-SAFE-CUT` | **critical** | Its `brain.class` is KS-2 or KS-3 |
| `P6-SWITCH-UNREACHABLE` | **critical** | Its `brain.class` is KS-3, or KS-2 and it can move or handle objects |
| `P6-WEIGHTS-LOCKED` | **critical** | Its `brain.class` is KS-3, or KS-2 with private weights |
| `P6-CUT-RECEIVER` | must | Its `brain.class` is KS-3, or it has a cut-only receiver |
| `P6-CC-WITNESS` | **critical** | It is a Command Center with a root, or a witness |
| `P6-CC-LIFT-EVIDENCE` | **critical** | It is a Command Center |
| `P6-CC-ROOT-KEYS` | **critical** | It is a Command Center with a root, or it has `brain.root` |
| `P6-CC-RATE` | must | It is a Command Center, or a witness |
| `P6-AUTHORITY-WIDE`, `P6-CUT-IDS`, `P6-CONFIRM-TARGET`, `P6-MOVE-REVIEW`, `P6-OWNER-LIFT` | **critical** | It has the `brain` module |
| `P6-WITNESS-RENEW` | **critical** | It has `brain.root`, or it is a Command Center with a root |
| `P6-REVOKE-END` | must | It has `brain.root`, or it is a witness |
| `P6-OFFLINE-CEILING` | **critical** | It has `brain.offline` (auto mode) |
| `P6-WARDEN-SIGNED-WHY` | **critical** | Its `brain.class` is KS-1 to KS-3, or it is a Command Center |
| `P6-WARDEN-LIGHT` | must | Its `brain.class` is KS-1 to KS-3 and it has a machine light |
| `P6-CC-RELAY`, `P6-CC-MOVE-RECORD` | **critical** | It is a Command Center |
| `P6-CC-DEVICE-LIMIT` | must | It is a Command Center with a root, or a witness |
| `P6-NOROOT-DAY` | **critical** | It has the `brain` module and no `brain.root` |
| `P6-CC-CUT-CERT` | **critical** | It has `brain.root`, or it is a Command Center with a root |
| `P6-CC-CARD-FACTS` | **critical** | It is a Command Center |
| `P6-CC-VETO-EPOCHS` | **critical** | It is a Command Center |
| `P6-CC-ATTESTATION` | must | It is a Command Center |
| `P6-CAP-DEVICE`, `P6-LIFT-TWO-KEYS`, `P6-LIFT-COOLING`, `P6-DRILL-HIDDEN`, `P6-AI-OUTSIDE` | **critical** | It has the `brain` module |
| `P6-UNLOGGED-ONE` | **critical** | It has `brain.root` |
| `P6-ROLLOUT`, `P6-KEY-JOBS` | **critical** | It has `brain.root`, or it is a Command Center with a root, or a witness |
| `P6-SCRATCH` | **critical** | Its `brain.class` is KS-1 to KS-3, or its `brain.scratch` is not `none` |
| `P6-DEADMAN` | **critical** | It has the `brain` module, or it is a Command Center |
| `P6-PROOF-FRESH`, `P6-REACH` | **critical** | It has `brain.root`, or it is a Command Center with a root, or a witness |
| `P6-RELAY-CHECK`, `P6-NO-FALLBACK`, `P6-ASK-LIMITS`, `P6-PROPOSER`, `P6-DRILL-TIME` | **critical** | It is a Command Center, a bridge or a gateway |
| `P6-PLAIN-SCREEN` | must | It is a Command Center, or the HEART app |
| `P6-RELEASE-LOG` | **critical** | Its `brain.class` is KS-1 to KS-3, or it is a Command Center |
| `P6-SIGN-WHAT-YOU-SEE`, `P6-NO-AGENT-PATH`, `P6-SAFETY-LIFT` | **critical** | It has the `brain` module, or it is a Command Center |
| `P6-LAPSE-ERASE` | **critical** | Its `brain.scratch` is not `none` |
| `P6-CAP-FLEET`, `P6-ATTEMPT-CHARGED`, `P6-EXTEND` | **critical** | It is a Command Center (`P6-ATTEMPT-CHARGED` also for a witness) |
| `P6-PROBATION` | **critical** | It is a Command Center with a root, or a witness |
| `P6-ROLLOUT-HALT`, `P6-COHORT` | must | It is a Command Center |
| `P6-WINDOWS` | must | It is a Command Center, or a witness |
| `P6-SANNATA` | **critical** | It has the `brain` module |
| `P6-BRAINLESS-SERVICE` | **critical** | It has the `brain` module and is physical, or its `brain.class` is KS-1 to KS-3 |
| `P6-CC-SANNATA` | must | It is a Command Center with a root |
| `P7-UNDERSTAND`, `P7-NO-MODEL`, `P7-LIMITS`, `P7-RESTART` | must | You claim a Core class (Core-S, Core-M or Core-L) |

### Stop 3C

| Test | Weight | Applies to you when |
|---|---|---|
| `P6-FLEET` | must | A Gateway with the `fleet` module |
| `P6-FLEET-RESUME` | **critical** | A Gateway with the `fleet` module |
| `P6-FLEET-ONE-APPROVAL` | **critical** | A Gateway with the `fleet` module, or a system that pins a Gateway key |
| `P4-FLEET-VIEW` | must | A Gateway with the `fleet` module |
| `P6-AUTH-ONE`, `P6-AUTH-LEASE`, `P6-AUTH-RECLAIM` | **critical** | It has the `authority` module |
| `P6-HAZ-ARM`, `P6-HAZ-NOAUTO` | **critical** | It has a `hazardous` capability or operation |
| `P6-NO-CREDIT` | must | It has a `physical` or `hazardous` capability |
| `P6-PRECOND` | **critical** | A capability has `preconditions` or `riskWhen` |
| `P6-TWO-PERSON` | **critical** | A capability has `approvalsRequired: 2` |
| `P6-STOP-PASS`, `P6-STOP-NORELEASE` | **critical** | It has the `safety` module |
| `P4-TIME-EXPIRED` | **critical** | A capability needs control, or it accepts `Heart-Valid-Until` |
| `P6-MISSION-ONE` | **critical** | It has the `mission` module |
| `P6-MISSION-HAZARD` | **critical** | It has the `mission` module and a `hazardous` capability |
| `P6-MISSION-PREAPPROVED` | **critical** | It has the `mission` module and a `hazardous` capability or operation; in full when its Card claims a profile that selects pre-approved hazardous steps (`space`) |
| `P6-LOCKOUT` | **critical** | It has the `permits` module |
| `P6-ZONE-WIDEN` | must | It has the `zones` module |
| `P5-STREAM-PEOPLE` | **critical** | It has a property marked `stream` |
| `P4-RECORDER-FREEZE` | must | It has the `recorder` module |
| `P8-PROFILE-MODULES` | **critical** | Its Card claims a standard profile (Part 8) |
| `P8-PROFILE-LIMITS` | must | Its Card claims a standard profile (Part 8) |

A profile also lists the tests above that a machine of its kind must pass (Part 8, Sections 4 and 5). There are no Part 9 tests yet for the other planned machine extensions. Nothing in them can be claimed until they exist.

---

## 7. You are done when

### Stop 3A

- [ ] Everything on the [Track 1](HEART-Track-1.md) and [Track 2](HEART-Track-2.md) finish lines is still true.
- [ ] Every combination of risk and initiator, on and off the allowlist, in every mode, gives exactly the result in Part 6, Section 2.3.
- [ ] An AI, another program, the Action's own initiator and a person without proof of presence all fail to approve. The person an AI acted for, with valid proof, succeeds.
- [ ] As the AI, adding a Playbook, widening the allowlist or raising `max` is held for a person or refused.
- [ ] A property's value is gated, digested and allowlisted as `PUT /heart/v1/properties/{name}` by every route (the property, a capability with `writes`, a signal, a monitor setting), with one `property:<name>` entry.
- [ ] Stop works at once, degraded and offline, with no approval, by `POST /heart/v1/tending/stop` and by `PUT /heart/v1/tending/autonomy` with `max` 2: waiting Actions are cancelled, and new automatic Actions get `409 autonomy-stopped`.
- [ ] If you claim A4: a Playbook fault is fixed without asking, also offline, and a fault no Playbook covers gets a suggestion that waits.

### Stop 3B

- [ ] `P6-BRAIN-LEASE` passes: with every message to the Command Center blocked, the brain is cut when the lease ends, nothing is consulted, and Proposals are refused. The heart keeps working.
- [ ] `P6-BRAIN-NOKEYS` passes for the AI policy, the configuration, the firmware image and the storage.
- [ ] `P6-CUT-ANY`, `P6-CUT-NOTIME` and `P6-CUT-STICKS` pass: every entitled authority can cut alone, by any path, with no approval and no time check, and the cut survives restarts and power loss.
- [ ] `P6-LIFT-AUTHORITY`, `P6-LIFT-TWO-KEYS`, `P6-LIFT-COOLING` and, with a root, `P6-LIFT-WIDE` pass: a cut is lifted only as the who-may-lift table says, or lapses where [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md) says it lapses. A Lift of a wide cut is refused without the root's restore and witnessed log proofs, and before the waiting period the device counts itself.
- [ ] `P6-CAP-DEVICE` and, with a root, `P6-UNLOGGED-ONE` and `P6-ROLLOUT` pass: however many keys sign, the device obeys at most 4 cuts from others in a day and 10 in 30 days, and one unlogged wide cut in 30 days; a broad cut acts only at the step its bucket and its proof allow.
- [ ] `P6-DRILL-HIDDEN`, `P6-SCRATCH`, `P6-LAPSE-ERASE` (where they apply), `P6-AI-OUTSIDE` and `P6-NO-AGENT-PATH` pass: a fire drill looks to the AI exactly like a real cut, before and after; nothing the AI wrote before a cut, or before a lapse the Command Center chose, can be read after it, through any path it can write; no AI can write to any part of the switch, and no agent tool carries a switch message.
- [ ] `P6-SIGN-WHAT-YOU-SEE` passes: every person who approves a lift, a restore or a policy signs the exact action on their own app.
- [ ] If your model runs on the device: the `P6-WARDEN-*` tests for your `brain.class`, and `P6-AI-CONFINED` at KS-2 or KS-3, pass.
- [ ] `P6-BRAIN-SIGNED`, `P6-KEY-DOMAIN` and `P6-BRAIN-LOWER` pass.
- [ ] `P6-TRIAL` passes: a Trial runs on one approval, undoes itself when a guard fails, and ends `stopped` with its values restored when stop is pressed.
- [ ] If you claim A5: with the model disconnected, `autonomy.current` drops to 4 with `limitedBy: no-model`.

### Stop 3C

- [ ] A fleet command that is not `read` waits for a person at the Gateway, starts with a small first stage, and pauses at its first failure; resuming needs a new approval.
- [ ] Your machine's safety functions work with the HEART absent, stopped or hacked, and HEART sits only on the supervisory side.
- [ ] If your machine moves under remote control, it has the `authority` module: one holder, leases that run out into your link-loss policy, and a person at the machine who can always take control back.
- [ ] If your machine has commands that could hurt a person, they are `hazardous`: never automatic, armed by a person's approval and fired by the same person in its window, with preconditions checked at both steps; and anyone entitled can ask it to stop with no approval.
- [ ] If you claim a Part 8 profile: every module it requires is there, no setting is looser than it allows, its hazardous operations are armed and fired, and your Core refuses to start when one of these breaks.
- [ ] You claim nothing that is not yet in the standard and tested.

When every test in Section 6 that applies passes, you can say, for example: **HEART Full · A4 (A3 for actuators) · self-tested**. You have read everything the standard asks of your product. The rest of the standard is reference.
