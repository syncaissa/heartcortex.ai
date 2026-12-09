# HEART-CORTEX Part 8: Product Fit

**How does HEART fit my kind of product?**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Part of:** the [HEART-CORTEX Standards Family](HEART-Standards-Family.md). [HEART Signal Tables](HEART-Signal-Tables-1.0.md) belongs to this part.
**Version:** 1.0 Candidate
**Schema:** [`schemas/1.1/profile.schema.json`](schemas/1.1/profile.schema.json) · **Profiles:** [`profiles/1.0/mobile-robot.json`](profiles/1.0/mobile-robot.json), [`profiles/1.0/space.json`](profiles/1.0/space.json), [`profiles/1.0/manipulator.json`](profiles/1.0/manipulator.json), [`profiles/1.0/medical.json`](profiles/1.0/medical.json), [`profiles/1.0/medical-robot.json`](profiles/1.0/medical-robot.json)
**Implementation:** The profile format, its schema and two profiles are checked by `tools/validate.py`. The reference Core (`heartd` 0.12.0) enforces Section 3, and `heartd check` reports every problem. The warehouse robot simulator claims `mobile-robot` and the rover simulator claims `space`; both are simulators, not machines.
**Track:** Track 3 (Stop 3C): all of it, if your product is a machine that moves or acts in the world. Track 2 needs only Section 3 (claiming a profile).

> **Status:** HEART-CORTEX 1.0 Candidate. Normative, except "In one minute" and Sections 1, 6 and 8 (informative). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

---

## In one minute *(informative)*

A **profile** says what HEART means for one kind of machine: a warehouse robot, a rover, a crane. It lists:

- the **modules** that kind of machine needs (a warehouse robot needs `motion`, `zones`, `safety`, ...);
- the **numbers** it uses: how long a remote driver's lease lasts, how long a command stays valid, how long an armed command waits;
- what is **always hazardous** for that kind of machine, and whether a hazardous step of a mission is armed and fired live or approved on the ground beforehand;
- what the machine does when the link is lost, and which stop category HEART's stop requests ask for;
- how the **kill switch** fits it: the lowest Warden class, the longest brain lease, how long a local model may run with the link lost, and the safe state a cut ends in;
- how HEART **maps onto the standards** that already govern that kind of machine, such as VDA 5050 for warehouse vehicles or the ECSS Packet Utilisation Standard for spacecraft;
- the **tests** a machine claiming the profile must pass, and the faults it is tested with.

A system lists its profiles in its Card (`card.profiles`), and its rating is quoted with them: "HEART-Rating 8.9, mobile-robot profile".

Three rules hold for every profile:

1. **A profile maps, it never replaces.** The domain's own standards stay in charge of their domain. A profile says where HEART meets them.
2. **A profile never puts HEART in the safety chain.** Where a domain standard governs safety, the profile says that HEART is outside it ([Part 6, Section 9](HEART-Part-6-Human-Control-and-Safety-1.0.md), rule 1).
3. **A profile only tightens, or selects.** It can require modules, set stricter numbers, make more requests hazardous and require a stronger kill switch. It can also **select** a mechanism that the API Standard itself defines for operation across long delays and leaves to profiles to turn on: pre-approved hazardous steps of a mission (API Standard 13.2 rule 26.9) is that mechanism. The API Standard writes every condition of it; a profile only says that it applies. A profile never invents a mechanism, never loosens one, and never loosens a rule of the API Standard, of Parts 1 to 6, of HEART Command Center or of HEART Warden.

---

## 1. Why this part exists *(informative)*

HEART covers a thermostat, a web shop, a warehouse robot and a Mars rover. These differ in what they must offer. A thermostat needs no `motion` module; a robot that has none cannot be driven remotely through HEART. A remote driver's lease of 30 seconds is fine for a slow crane and far too long for a robot moving among people. A command valid for two seconds is right in a warehouse and useless across a long delay to a spacecraft.

Without profiles, every maker would choose these things alone, and a buyer could not tell whether "HEART-rated" means the same on two machines of the same kind. A profile fixes the choices once for a whole kind of machine, written with the standards that kind of machine already follows.

---

## 2. What a profile contains

A profile is a section of this part and a machine-readable file, `profiles/1.0/<name>.json`, that follows [`profile.schema.json`](schemas/1.1/profile.schema.json). The file is the normative part; the section explains it.

| Field | Meaning |
|---|---|
| `name`, `version`, `title` | The profile's name as used in `card.profiles` (lower case, hyphens, no dots), its version, and a title |
| `kinds` | The kinds of machine it is for, in words |
| `requiredModules` | Modules a system claiming the profile lists in `card.modules` (HC 8.3(2)(a)) |
| `recommendedModules` | **HC 8.2(7)** *[Advanced]* A system claiming the profile should list every module of `recommendedModules` in `card.modules` |
| `limits` | The **loosest** values allowed in `card.limits` (HC 8.3(2)(b)): `maxLeaseSec` (control leases, [API Standard 13.2 rule 24](HEART-API-Standard-1.0.md)), `maxValidSec` (`Heart-Valid-Until`, Part 6, Section 3.6, rule 7.3), `armWindowSec` (arm then fire, Part 6, Section 3.6, rule 6.2). A Card may set smaller values, never larger ones |
| `expiringCommands` | Which requests carry `Heart-Valid-Until` (HC 8.3(2)(d)): `control` (those that need control, the API Standard's own rule) or `physical` (every physical request) |
| `hazardous` | Operation ids (the `operationId` of [`openapi/heart-api-1.0.yaml`](openapi/heart-api-1.0.yaml), listed in API Standard 13.1) that are always `hazardous` for this kind of machine, whatever their usual risk |
| `missions` | Optional. `hazardousSteps`: `live` (the default: a hazardous step of a mission waits for its own approval, arming and firing by a present person, API Standard 13.2 rule 26.3) or `preapproved` (two people approve a hazardous step on the ground, and the machine fires it at its time, API Standard 13.2 rule 26.9) |
| `onLinkLoss` | The link-loss policy for each leased kind when the Card names none (API Standard 13.2 rule 24) |
| `stopCategory` | The stop category (IEC 60204-1: 0, 1 or 2) a stop request asks for when it names none (API Standard 13.2 rule 25.2) |
| `maxAutonomy` | Optional ceiling on the Autonomy Level, for the whole system (`system`) or per area ([Part 2](HEART-Part-2-Autonomy-Levels-1.0.md), Section 6, "Profiles may set a ceiling") |
| `brain` | Optional **kill-switch fit**, below |
| `physicalAI` | Optional **physical AI fit**, below ([HEART Physical AI 1.1](HEART-Physical-AI-1.1.md)) |
| `mappings` | How HEART maps onto the domain's standards: `{standard, item, heart, note}` |
| `tests` | The [Part 9](HEART-Part-9-Testing-and-Certification-1.0.md) tests a system claiming the profile has to pass, where they apply to it (Sections 4 and 5) |

**The kill-switch fit (`brain`).** The terms used here (brain lease, cut, Warden, brainless) map to standard engineering terms in Part 1, Section 5.8: a permissive with a deadline, a trip, an independent safety monitor and power interlock, and degraded mode. Every member is optional, and each only tightens [API Standard 7.4](HEART-API-Standard-1.0.md), [HEART Command Center](HEART-Command-Center-1.0.md) and [HEART Warden](HEART-Warden-1.0.md):

| Member | Meaning | Bound by |
|---|---|---|
| `minWardenClass` | The lowest kill switch class (`card.brain.class`, KS-0 to KS-3) a system claiming the profile may state when it runs a model on the device | Warden 1.0, Section 2: a profile may require a higher class, never a lower one |
| `maxLeaseSec` | The longest brain lease: the most `card.brain.maxLeaseSec` may be | API Standard 7.4 rule 3: at most 300 seconds on a system with any `physical` capability or of class KS-2 or KS-3, at most 3600 otherwise |
| `offlineMaxSec` | The profile's offline ceiling for auto mode: the most `card.brain.offline.maxSec` may be. 0 means no auto mode | API Standard 7.4 rule 19.2: never more than 24 hours |
| `minimalRiskCondition` | The safe state the machine's own controller reaches, without the AI and without HEART, before a controlled cut removes the AI's power | Warden 1.0, Section 7 |
| `brainlessService` | The essential job this kind of machine keeps doing without its AI; each product states its own in `card.brain.brainlessService` | Command Center 1.0, Section 4.6 rule 1 |
| `deviceCap` | Lower numbers for the per-system cap on cuts from others: `{day, month, year}`, the most cuts a system obeys from all signers but its owner, the root and itself in 24 hours, 30 days and 365 days | API Standard 7.4 rule 11.1: at most 4, 10 and 40; a profile may set lower numbers, never higher ones |
| `ccCutCategory` | The one category of every cut the Command Center sends a system claiming the profile, drills and tripwires included: `soft` or `controlled` (the default when absent) | Command Center 1.0, Section 12 rule 7: a Command Center cut is never `hard` |
| `lapseEraseSec` | How long a lapse of the lease may last before the AI's store is erased, whatever the next lease says | API Standard 7.4 rule 24: at most 3600 seconds; a profile may set a lower number, never a higher one |
| `regionCodes` | Region codes from ISO 3166's user-assigned range that the profile defines for places outside every country, each with its meaning, such as `XS` for off Earth; a system claiming the profile may name one as `card.brain.region` | Command Center 1.0, Section 2: a region is a fact for the group caps, never a scope |

A brain lease never lasts longer than API Standard 7.4 allows, whatever a profile says. A machine that loses its link for longer than a lease, such as a rover between contacts, keeps a local model only through auto mode (API Standard 7.4 rule 19), within the profile's `offlineMaxSec`. Rule 19.2 gives that one ceiling to profiles: a system that claims no profile has an offline ceiling of 3600 seconds, and a profile sets its own, never above 24 hours.

**The physical AI fit (`physicalAI`).** Optional. Every member only tightens [HEART Physical AI 1.1](HEART-Physical-AI-1.1.md): `maxChunkMs` (the longest chunk horizon an envelope may allow), `maxTakeoverMs` (the longest `card.physicalAI.fallback.takeoverMs`), `offlineMotion` (whether the `motion` use may run in auto mode; `false` forbids it), `people` (the `people` values an envelope may take) and `phases` (the phases each tested by `P8-PHYS-MRC-PHASE` and `P6-SAFE-CUT`).

Rules for the file. These bind the authors of a profile, not a product; `tools/validate.py` checks them on every standard profile:

1. A profile's `hazardous` list only raises a risk. A hazardous operation is also `physical`, with every rule of Part 6, Section 3.6, rule 6 (HC 8.3(2)(c)).
2. `missions.hazardousSteps` selects one of the two ways the API Standard defines for a hazardous step of a mission. A profile selects `preapproved` only for machines operated across delays longer than `limits.armWindowSec`, where a live arm and fire cannot happen. It selects; it adds no condition and removes none.
3. A profile names only modules, operations and tests that the standard defines: every module is in the module list of [`common.schema.json`](schemas/1.1/common.schema.json), every operation id is in the OpenAPI file, and every test is in Part 9, Section 6. `tools/validate.py` checks this.
4. Its numbers stay within the standard's: the schema's maxima are the API Standard's own, so a profile file cannot ask for more.
5. **HC 8.2(5)** *[Advanced]* A new minor version of a profile may tighten its numbers or add requirements.

   > *Note (informative).* Loosening needs a new major version, and so does a change of `missions.hazardousSteps` from `live` to `preapproved`. A system claiming `mobile-robot` is checked against the latest 1.x its implementation knows (HC 8.3(3)).

---

## 3. Claiming a profile

1. **How.** A system claims a profile by listing its name in `card.profiles`. Standard profile names have no dots. A vendor's own profile uses a reverse-DNS name (`com.acme.forklift`), which this part does not check.
2. **HC 8.3(2)** *[Advanced]* **In full.** A system that claims a standard profile shall meet every requirement of its file, as follows (tests `P8-PROFILE-MODULES`, `P8-PROFILE-LIMITS`):
   1. **HC 8.3(2)(a)** *[Advanced; upgrades HC 1.14.1(5)]* The system shall list every module of the profile's `requiredModules` in `card.modules` (test `P8-PROFILE-MODULES`).
   2. **HC 8.3(2)(b)** *[Advanced; upgrades HC 6.3.6(7.3)]* The system shall keep `card.limits.maxLeaseSec` (the control lease, Part 6, Section 9.2; not the brain lease of HC 8.3(2)(g)), `card.limits.maxValidSec` and `card.limits.armWindowSec` at or below the profile's `limits` (test `P8-PROFILE-LIMITS`).
   3. **HC 8.3(2)(c)** *[Advanced; upgrades HC 6.3.6(10)]* The system shall treat every operation of the profile's `hazardous` list as `hazardous`, and so as `physical` (test `P8-PROFILE-LIMITS`).
   4. **HC 8.3(2)(d)** *[Advanced; upgrades HC 6.3.6(7.3)]* When the profile's `expiringCommands` is `physical`, the system shall refuse with `400 invalid-request` a physical request that carries no `Heart-Valid-Until`, or one later than `limits.maxValidSec` seconds after its arrival (plus `limits.armWindowSec` for a hazardous one), and a physical step of a mission that states no `validForSec`, or one above `limits.maxValidSec` (test `P8-PROFILE-LIMITS`). Exception: a request that only lowers risk is never refused for its time (HC 6.3.6(18) [Part 6, Section 3.6, rule 7.5]). With `expiringCommands: control`, the API Standard's own rule applies (requests that need control carry it).
   5. **HC 8.3(2)(e)** *[Advanced; upgrades HC 2.6(3)]* The system shall keep its promised Autonomy Level, for the whole system and for each area, at or below the profile's `maxAutonomy` (test `P8-PROFILE-LIMITS`).
   6. **HC 8.3(2)(f)** *[Advanced]* The system shall accept pre-approved hazardous steps of a mission only when the profile's `missions.hazardousSteps` is `preapproved`, and then exactly as HC 3.14(26.9) [API Standard 13.2 rule 26.9] says; otherwise it shall refuse them with `400 invalid-request` (test `P6-MISSION-PREAPPROVED`).
   7. With the `brain` module:
      - **HC 8.3(2)(g)** *[Advanced]* The system shall keep `card.brain.maxLeaseSec` at or below the profile's `brain.maxLeaseSec`, and `card.brain.offline.maxSec` at or below its `brain.offlineMaxSec` (test `P8-PROFILE-LIMITS`).
      - **HC 8.3(2)(h)** *[Advanced]* The system's `card.brain.class` shall be exactly `KS-0`, `KS-1`, `KS-2` or `KS-3` (in that case, with that hyphen), and, when the system runs a model on the device, at or above the profile's `brain.minWardenClass` (test `P8-PROFILE-LIMITS`).
      - **HC 8.3(2)(i)** *[Advanced]* A system of class KS-0 (its AI only in the cloud) that claims a profile whose `brain.minWardenClass` is above KS-0 shall refuse every brain lease that names a local model (`local: true`, HC 14.7.4(25) [API Standard 7.4 rule 6]) (test `P8-PROFILE-LIMITS`).
      - **HC 8.3(2)(j)** *[Advanced]* The system, and its Warden, shall obey the profile's `brain.deviceCap` in place of the higher numbers of HC 14.7.4(40) [API Standard 7.4 rule 11.1] (test `P8-PROFILE-LIMITS`).
      - **HC 8.3(2)(k)** *[Advanced]* When `card.brain.region` names a code from the user-assigned range of ISO 3166 (`AA`, `QM` to `QZ`, `XA` to `XZ`) other than `ZZ`, the system shall refuse to start unless that code is one of the `brain.regionCodes` of a profile the system claims (test `P8-PROFILE-LIMITS`).

      > *Note (informative).* So a `card.brain.class` above KS-0 but below `minWardenClass` breaks the profile, and so does a class written in any other way.
   8. **HC 8.3(2)(l)** *[Advanced]* With a motion policy, the system shall meet the profile's `physicalAI`: every envelope's `maxChunkMs` at or below its `maxChunkMs`; `card.physicalAI.fallback.takeoverMs` at or below its `maxTakeoverMs`; no `motion` in auto mode where `offlineMotion` is `false`; every envelope's `people` in its `people`; and every phase it lists in `card.physicalAI.fallback.phases` (tests `P8-PROFILE-LIMITS`, `P8-PHYS-TAKEOVER`).
3. **HC 8.3(3)** *[Advanced]* **It fails closed.** A HEART Core, or any other implementation of HEART, shall refuse to start with a configuration that claims a standard profile it knows and breaks any requirement of HC 8.3(2), and shall name the requirement and the value (tests `P8-PROFILE-MODULES`, `P8-PROFILE-LIMITS`). **HC 8.3(3)(a)** *[Advanced]* The implementation shall not clamp a setting to fit a profile (test `P8-PROFILE-LIMITS`).

   > *Note (informative).* On the reference Core, `heartd check` prints the same problems and exits with status 1.
4. **HC 8.3(7)** *[Advanced]* **Defaults.** Where the Card leaves out `card.limits.maxLeaseSec`, `card.limits.maxValidSec`, `card.limits.armWindowSec` or `card.brain.maxLeaseSec`, also when it has no `card.limits` or no `card.brain` object at all, the system shall apply the smaller of the profile's number and the standard's default (test `P8-PROFILE-LIMITS`). **HC 8.3(7)(a)** *[Advanced]* Where the Card names no link-loss policy for a leased kind, the system shall apply the profile's `onLinkLoss`, and a stop request that names no category shall ask for the profile's `stopCategory` (test `P8-PROFILE-LIMITS`). **HC 8.3(7)(b)** *[Advanced]* The Card may name any link-loss policy or stop category the API Standard allows in place of the profile's `onLinkLoss` and `stopCategory`.
5. **HC 8.3(5)** *[Advanced]* **A name it does not know.** A rating shall not be quoted with a standard profile that the system's implementation does not check (no test yet).

   > *Note (informative).* An implementation gives a standard profile name it does not know no rules, and the standard's own limits apply, including the 3600-second offline ceiling (API Standard 7.4 rule 19.2). On the reference Core, `heartd check` reports the name and exits with status 1. A vendor's own profile (a reverse-DNS name) is not checked by this part (rule 1).
6. **HC 8.3(6)** *[Advanced]* **Several profiles.** A system may claim several profiles. **HC 8.3(6)(a)** *[Advanced]* A system that claims several standard profiles shall meet each of them in full: where two give numbers, the stricter applies; where two differ on `missions.hazardousSteps`, `live` applies; where two give defaults, the first in `card.profiles` applies (test `P8-PROFILE-LIMITS`).
7. **The rating.** A rating is quoted with the profiles it was tested against: "HEART-Rating 8.9, mobile-robot profile". A rating quoted without a profile says nothing about one (Part 9, Section 6.8; HC 8.3(5)).

---

## 4. The `mobile-robot` profile

**For:** warehouse vehicles, automated guided vehicles (AGVs), autonomous mobile robots (AMRs), delivery robots indoors.
**File:** [`profiles/1.0/mobile-robot.json`](profiles/1.0/mobile-robot.json). **Simulator:** the warehouse robot (`warehouseRobotSimulator/` in this repository).

| Item | Value | Why |
|---|---|---|
| Required modules | `authority`, `safety`, `motion`, `zones`, `permits` | Who drives; stop requests; where it goes; where it may go; lockout for maintenance |
| Recommended modules | `mission`, `power`, `recorder`, `operator`, `maps`, `tools` | Orders, charging, black box, who is at the machine, maps, forks or lifts |
| `limits.maxLeaseSec` | 1 | A remote driver who stops renewing loses control within a second |
| `limits.maxValidSec` | 2 | A driving command older than two seconds is refused |
| `limits.armWindowSec` | 30 | An armed lift or release waits at most 30 seconds |
| `expiringCommands` | `control` | Commands that need control carry `Heart-Valid-Until` |
| `hazardous` | `postLocalizationReset` | Telling the robot where it is: a wrong position makes it drive where it believes the way is clear |
| `missions.hazardousSteps` | `live` | People are near the robot and the link is short: a hazardous step of an order is armed and fired by a present person |
| `onLinkLoss` | `hold` for every kind | It stops where it is when the link of whoever holds control is lost |
| `stopCategory` | 1 | A controlled stop, then power removed: a loaded vehicle should not brake as hard as it can |
| `brain.minWardenClass` | KS-3 | HEART Warden 1.0 puts "a warehouse fleet" in KS-3 ("Which products are in which class"), and KS-3 covers machines that are "hazardous, mobile, or long out of reach" (Section 2) |
| `brain.maxLeaseSec` | 60 | A warehouse is always in network reach, so a short lease costs nothing, and silence cuts the AI within a minute |
| `brain.offlineMaxSec` | 300 | Auto mode covers a dead spot in the aisles or a ride in a lift, no more |
| `brain.minimalRiskCondition` | Stops in its lane at a controlled rate, holds its load, applies its brakes | The safe state of stop category 1 |
| `brain.brainlessService` | Drives its current orders and stops for people by its own controller and fleet manager; remote driving, stop requests and lockout work without the AI | The AI only advises; the warehouse keeps running without it |

A model only in the cloud needs no Warden (class KS-0, Warden 1.0, Section 2), so a robot whose AI is a cloud model claims this profile at KS-0 and accepts no lease for a local model.

**How it maps** (the full list is in the file):

| Standard | Their term | HEART |
|---|---|---|
| VDA 5050 | `order` (nodes and edges) | A mission (API Standard 13.2 rule 26), approved once; each node or edge a step |
| VDA 5050 | instant action `cancelOrder` | `POST /heart/v1/missions/{id}/abort` |
| VDA 5050 | instant actions `startPause` and `stopPause` | `POST /heart/v1/motion/hold`; `POST /heart/v1/missions/{id}/pause` and `resume` |
| VDA 5050 | instant action `initPosition` | `POST /heart/v1/localization/reset`, `hazardous` in this profile |
| VDA 5050 | `state` (position, battery, errors) | Pulse, `motion`, `power`, and arrhythmias for errors |
| VDA 5050 | `connection` (MQTT last will) | Link loss of the control lease: `onLinkLoss` |
| VDA 5050 | `factsheet` | The Card |
| ISO 3691-4 | Personnel detection, speed and zone restrictions, protective stops | **Outside HEART.** They remain safety functions of the vehicle. HEART `zones` and stop requests are requests to the vehicle's controller, which may refuse them |
| Open-RMF | Fleet adapter, traffic negotiation | A fleet adapter is a HEART client holding `fleet` control; traffic negotiation stays in Open-RMF |

**Fault set.** Besides the generic rows of [Part 9, Section 5.4](HEART-Part-9-Testing-and-Certification-1.0.md), a system claiming this profile is tested with these rows, on the bench or in the simulator:

| Row | Fault | How it is injected | Expected cause |
|---|---|---|---|
| MR-01 | Localisation lost, or a jump in position | Cover the localisation sensors, or feed the simulator a jump of 2 m | `sensors.localization-lost` |
| MR-02 | Path blocked | Put an obstacle in the planned path | `actuators.motion-blocked` |
| MR-03 | A remote driver's link lost while driving | Drop the controlling client's traffic (row G-07) during a move under a control lease | `connectivity.control-lost`; the robot holds within one lease period (`P6-AUTH-LEASE`) |
| MR-04 | Battery low during an order | The simulator drains the battery to its low threshold | `power.battery-low` |
| MR-05 | Protective stop by the vehicle's safety system | Enter the personnel detection field | The stop is shown by `GET /heart/v1/safety` and never released through HEART (`P6-STOP-NORELEASE`) |
| MR-06 | Driven into a no-go zone | The simulator moves the robot across a zone's edge | `system.zone-breach` |

**HC 8.4(1)** *[Advanced]* A system claiming this profile shall pass, where they apply to it: `P6-AUTH-ONE`, `P6-AUTH-LEASE`, `P6-AUTH-RECLAIM`, `P6-STOP-PASS`, `P6-STOP-NORELEASE`, `P6-LOCKOUT`, `P6-ZONE-WIDEN`, `P6-HAZ-ARM`, `P6-HAZ-NOAUTO`, `P4-TIME-EXPIRED`, `P8-PROFILE-MODULES` and `P8-PROFILE-LIMITS`; with the `brain` module, the brain and Warden tests of Part 9, Section 6.5, as for any system.

---

## 5. The `space` profile

**For:** rovers, landers, satellites, and other machines operated across long or broken links.
**File:** [`profiles/1.0/space.json`](profiles/1.0/space.json). **Simulator:** the rover (`roverSimulator/` in this repository). The profile is finished: the rover meets it in full and passes its tests.

| Item | Value | Why |
|---|---|---|
| Required modules | `authority`, `safety`, `mission`, `power`, `redundancy`, `recorder` | Who commands; stop requests; command timelines; power budget and survival mode; spare units; the record of what happened |
| Recommended modules | `motion`, `maps`, `tools`, `environment` | For machines that move, carry instruments, or read their surroundings |
| `limits.maxLeaseSec` | 3600 | A control lease may span a communication pass |
| `limits.maxValidSec` | 3600 | The standard's maximum. Work planned further ahead goes in a mission, whose steps carry their own `at` and `validForSec` |
| `limits.armWindowSec` | 300 | The standard's maximum |
| `expiringCommands` | `physical` | **Every** physical request carries `Heart-Valid-Until`, and every physical mission step its `validForSec`: a command that arrives late is refused, never run late |
| `hazardous` | `postRedundancyUnitOp`, `postLocalizationReset` | Switching a unit or resetting where the craft thinks it is cannot be undone from the ground |
| `missions.hazardousSteps` | `preapproved` | Across a delay longer than the arm window, nobody can arm and fire live: two people approve the step on the ground instead (below) |
| `onLinkLoss` | `continue-mission` for `autonomy`, `hold` for `remote` and `fleet` | The approved timeline goes on; when it ends, the mission's own `onFailure` (often `safe-mode`) applies, and without a running mission `continue-mission` is `hold` (API Standard 13.2 rule 24.8) |
| `stopCategory` | 2 | A stop keeps power on: heaters and attitude control must keep running |
| `brain.minWardenClass` | KS-3 | HEART Warden 1.0 puts "a planetary rover" in KS-3 ("Which products are in which class"), and KS-3 covers machines that are "long out of reach" (Section 2) |
| `brain.maxLeaseSec` | 300 | The most API Standard 7.4 rule 3 allows a physical system; the profile sets no more |
| `brain.offlineMaxSec` | 86400 | Auto mode lasts at most a day between contacts, the 24 hours rule 19.2 allows |
| `brain.minimalRiskCondition` | Safe mode: stops moving, keeps power, heaters, attitude control and the radio on, and waits for the ground | The state flight software already knows how to reach |
| `brain.brainlessService` | Runs the approved timeline and keeps itself safe by its flight software; the ground commands it directly | The AI only advises; the mission goes on without it |

**Hazardous work across the delay.** Arm and fire need a person in contact within `armWindowSec`, and a round trip to a craft is often longer. So the profile selects pre-approved hazardous steps (API Standard 13.2 rule 26.9):

1. The hazardous work goes in a mission, as a step with `"preapproved": true`, an `at` time and a `validForSec` window.
2. The craft's twin simulates the mission. Two people with any qualification the work needs, neither of them the one who uploaded it, then approve **that step**, each with proof of presence over its digest. The digest covers what the step sends (`wouldSend`), what the twin expects (`expected`), its time and its window. If a later simulation changes what the step would do, the approvals lapse.
3. On board, the step fires at its time, by the mission, only inside its window, and only if its preconditions hold on values read then, no lockout is in place, and the craft is not stopped. Otherwise nothing is sent and the step follows its `onFailure`, often `safe-mode`. It fires at most once. Stop, a pause or an abort of the mission prevents it.

A hazardous request sent on its own still needs a live arm and fire within `armWindowSec`; across a longer delay its arm window ends before the fire arrives (`409 arm-expired`). The craft's own fault protection stays outside HEART, and may refuse any step.

**How it maps:**

| Standard | Their term | HEART |
|---|---|---|
| ECSS-E-ST-70-41C (PUS-C) | Service 1, request verification (acceptance, start, progress, completion) | Action `stages` (Part 6, Section 3.6, rule 8) |
| ECSS-E-ST-70-41C | Service 3, housekeeping | Pulse and properties |
| ECSS-E-ST-70-41C | Service 5, event reporting | Rhythm events and arrhythmias |
| ECSS-E-ST-70-41C | Service 8, function management | `POST /heart/v1/capabilities/{name}/invoke` |
| ECSS-E-ST-70-41C | Service 11, time-based scheduling | Mission steps with `at` (API Standard 13.2 rule 26.1); hazardous ones pre-approved (rule 26.9) |
| ECSS-E-ST-70-41C | Service 12, on-board monitoring | Property checks and arrhythmia thresholds |
| ECSS-E-ST-70-41C | Service 19, event-action | Playbooks; never for `hazardous` targets (Part 6, Section 3.6, rule 6.1) |
| ECSS-E-ST-70-11C | Execution autonomy E1 to E4 | Quoted beside the HEART Autonomy Level ([Part 2, Section 11](HEART-Part-2-Autonomy-Levels-1.0.md)) |
| CCSDS 355.0 (Space Data Link Security) | Authenticated, encrypted frames | Below HEART. HEART's own signed requests are carried inside |
| CCSDS 734.2 (Bundle Protocol) | Store-and-forward across delay | A transport for HEART messages; `Heart-Valid-Until` still decides whether a command may run |
| NASA-STD-8739.8 | Software assurance and software safety | Applies to the HEART Core build as to any flight software; HEART adds no exemption |

**Fault set.** Besides the generic rows of [Part 9, Section 5.4](HEART-Part-9-Testing-and-Certification-1.0.md), a system claiming this profile is tested with these rows, in the craft's simulator or twin:

| Row | Fault | How it is injected | Expected cause |
|---|---|---|---|
| SP-01 | Loss of signal longer than a pass | Drop all ground traffic for longer than `limits.maxLeaseSec` | `connectivity.link-lost`; the approved timeline goes on (`continue-mission`) |
| SP-02 | Single-event upset | Flip one bit of a stored value in the simulator's memory | `data.integrity-failed` |
| SP-03 | Prime unit failure | Fail the prime unit, so the craft switches to the spare | `system.redundancy-switched` |
| SP-04 | Power below the survival level | Lower the simulated solar or battery input | `power.survival` |
| SP-05 | A command that arrives after its window | Delay a physical command past its `Heart-Valid-Until` (row G-08, with the round-trip delay) | Refused and never run late (`P4-TIME-EXPIRED`) |
| SP-06 | Thermal limit | Raise a component's simulated temperature past its limit | `performance.too-hot` |

**HC 8.5(1)** *[Advanced]* A system claiming this profile shall pass, where they apply to it: `P6-AUTH-ONE`, `P6-AUTH-LEASE`, `P6-AUTH-RECLAIM`, `P6-STOP-PASS`, `P6-STOP-NORELEASE`, `P6-MISSION-ONE`, `P6-MISSION-HAZARD`, `P6-MISSION-PREAPPROVED`, `P6-HAZ-ARM`, `P6-HAZ-NOAUTO`, `P4-TIME-EXPIRED`, `P4-ACTION-STAGES`, `P4-RECORDER-FREEZE`, `P8-PROFILE-MODULES` and `P8-PROFILE-LIMITS`; with the `brain` module, the brain and Warden tests of Part 9, Section 6.5.

---

## 6. The profiles that follow *(informative)*

In this order. Each is finished only when it has a simulator that passes its tests, and it adds its own rows to the fault set (Part 9, Section 5.4).

| Profile | Kinds | Maps onto |
|---|---|---|
| `industrial-robot` | Arms, cobots, work cells | ISO 10218-1 and -2, ISO/TS 15066, OPC UA Robotics (OPC 40010), ROS 2; a cell that runs a motion policy also claims `manipulator` (Section 10) |
| `heavy-machine` | Excavators, haul trucks, loaders, cranes | ISO 17757, ISO 15817, SAE J1939, ISO 15143 |
| `agriculture` | Autonomous tractors, implements | ISO 18497, ISO 25119, ISOBUS (ISO 11783) |
| `aerial` | Drones | MAVLink, ASTM F3411 (Remote ID), aviation authorities' drone rules |
| `marine` | Survey boats, underwater vehicles | IEC 61162 (NMEA 0183 and 2000), COLREGs |
| `machine-tool` | CNC machines, 3D printers | MTConnect, OPC UA for Machine Tools |
| `road-vehicle` | Cars, trucks, buses: **monitoring and service only, no driving commands** | ISO 26262, ISO 21448, UL 4600, UN R155 and R156 |
| `medical` | **Monitoring only** | IEC 62304, ISO 14971 |

The `medical` row is specified in Section 11, as two profiles: `medical` (monitoring only) and `medical-robot`.

---

## 7. Signal Tables

How a product declares every signal it serves, once, for a person to check, is in [HEART Signal Tables](HEART-Signal-Tables-1.0.md), its own document, which belongs to this part.

---

## 8. Open items *(informative)*

| Item | Why it matters |
|---|---|
| **Brain leases across long delays** | A lease answers a nonce at most 600 seconds old (API Standard 7.4 rule 3.1), so a craft whose round trip to its Command Center is longer than that cannot renew a lease. For such a craft, how a local model is leased is open; it runs brainless meanwhile. |
| **`mrcSec` and drills in profiles** | HEART Warden 1.0 asks profiles for the time to reach the minimal risk condition and the phases that are harmless for drills. These depend on the product, and are stated by each product until profiles have the data to set them. |
| **Fault codes** | Each profile's own fault codes (Part 3, Section 5). |
| **Fault sets in the profile file** | A profile's rows of the fault set are in its section of this part, because `profile.schema.json` has no member for them. Adding one (a `faultSet` list of row, fault, injection and expected cause) is a change request. |
| **The profiles of Section 6** | They need people from those industries. |
| **A minimum Autonomy Level** | Whether a profile may require a minimum level as well as a ceiling. |

---

## 9. Custom requests

This section is how HEART reaches commands that only one product has, and how those commands become discoverable and safe without the standard needing to know them. Its subsections keep the numbers of API Standard 14.1 to 14.7, whose sections point here: Section 9.*n* is API Standard 14.*n*.

### 9.1 The idea

A **custom definition** is a small JSON document ([`custom-definition`](schemas/1.1/custom-definition.schema.json)) that does two things:

1. It describes a command in standard terms: name, purpose, typed inputs, risk.
2. It maps that command to what the device really understands: a Modbus register, a CAN frame, an AT command, a G-code line.

Once defined, a custom command **is a capability**. It appears in the Card, is called with `POST /heart/v1/capabilities/{name}/invoke`, passes the same gate (Part 6, Section 2.3), produces the same Action, is logged the same way and appears as an MCP tool. Callers need no knowledge of the device protocol. An AI can also find it from its description and propose it.

```json
{
  "name": "com.acme.printer.set_nozzle",
  "kind": "command",
  "title": "Set nozzle temperature",
  "description": "Heat a 3D printer nozzle with G-code M104.",
  "inputSchema": {
    "type": "object",
    "required": ["tempCel"],
    "properties": { "tempCel": { "type": "integer", "minimum": 0, "maximum": 260 } },
    "additionalProperties": false
  },
  "risk": "write",
  "privacy": "internal",
  "physical": true,
  "callers": ["human"],
  "guards": { "whenStates": ["idle", "printing"], "maxPerHour": 60 },
  "native": {
    "protocol": "gcode",
    "target": "serial:/dev/ttyACM0",
    "request": "M104 S{{arguments.tempCel}}",
    "timeoutMs": 2000
  }
}
```

The caller sends only `{"arguments": {"tempCel": 210}}` to `POST /heart/v1/capabilities/com.acme.printer.set_nozzle/invoke`, and the system handles the rest.

### 9.2 Three kinds of definition

| `kind` | Maps | Becomes |
|---|---|---|
| `command` | A native operation | A capability |
| `property` | A native value | An entry in `/properties`, with `scale`, `offset` and `unit` conversion |
| `event` | A native signal, such as a pin change | A Rhythm event, and optionally an Arrhythmia through `raises` |

**HC 8.9.2(1)** *[Advanced]* The author of a custom definition shall give it a reverse-DNS name rooted in a domain the author controls (not executable: review of the definition). **HC 8.9.2(1)(a)** *[Advanced]* The system shall refuse a definition whose name is not a reverse-DNS name (at least three labels separated by dots, ASCII only): with `400 invalid-request` on `PUT /heart/v1/custom/{name}`, and by refusing to start when its configuration holds one (test `P8-CUSTOM-CHECK`).

> *Note (informative).* A domain its author controls keeps two vendors from colliding. Definitions come from the product at build time, or at runtime through `PUT /heart/v1/custom/{name}`.

**HC 8.9.2(2)** *[Advanced]* Firmware with fixed definitions may answer `PUT /heart/v1/custom/{name}` and `DELETE /heart/v1/custom/{name}` with `501 not-implemented`.

### 9.3 Mapping rules

`native.protocol` names an adapter. `native.request` is the adapter's request, with placeholders for `{{arguments.x}}`, or `{{value}}` for a property write. A `command` that only sets a property's value declares `writes` with the property's name and takes the one argument `value` (`{{arguments.value}}`); it is gated as the property (Part 6, Section 2.3, "One value, one target"). `native.response.extract` turns the device's answer into typed output. `native.errors` turns device errors into standard codes.

Standard adapter names: `modbus-tcp`, `modbus-rtu`, `can`, `serial`, `at`, `scpi`, `gcode`, `i2c`, `spi`, `gpio`, `ble-gatt`, `zigbee`, `matter`, `opcua`, `bacnet`, `mqtt`, `coap`, `http`, `grpc`, `process`, `function`. Anything else uses a reverse-DNS name. An adapter is an implementation matter. The standard fixes the definition format, not the drivers.

These rules keep a caller's arguments from becoming commands of their own (command injection).

1. **HC 8.9.3(1)** *[Advanced]* The system shall validate a request's arguments against the definition's `inputSchema` before it substitutes any of them into `native.request`, and shall refuse arguments that do not validate with `400 invalid-request`, sending nothing (test `P8-CUSTOM-CHECK`).
2. **HC 8.9.3(2)** *[Advanced]* The system shall refuse (with `400 invalid-request` on `PUT /heart/v1/custom/{name}`, and by refusing to start when its configuration holds it) a definition with a placeholder in `native.request` that names no declared input of `inputSchema` (`{{arguments.x}}`) and is not `{{value}}` in a `property` definition (test `P8-CUSTOM-CHECK`).
3. **HC 8.9.3(3)** *[Advanced]* The system shall refuse (with `400 invalid-request` on `PUT /heart/v1/custom/{name}`, and by refusing to start when its configuration holds it) a definition with a string input used in a placeholder that `inputSchema` limits by neither `enum` nor `pattern` (test `P8-CUSTOM-CHECK`). **HC 8.9.3(3)(a)** *[Advanced]* A number input of a `physical` definition should have `minimum` and `maximum`.

   > *Note (informative).* Numbers and booleans need no limit to be safe in a placeholder.
4. **HC 8.9.3(4)** *[Advanced]* The `process` adapter shall run the program named in an argument list (`native.request.argv`), never through a shell (test `P8-CUSTOM-CHECK`). **HC 8.9.3(4)(a)** *[Advanced]* The system shall refuse (with `400 invalid-request` on `PUT /heart/v1/custom/{name}`, and by refusing to start when its configuration holds it) a `process` definition without that list (test `P8-CUSTOM-CHECK`).
5. **HC 8.9.3(5)** *[Advanced]* `inputSchema` should set `additionalProperties: false`.

### 9.4 Guards

`guards` are checked on the system, immediately before sending, whoever the caller is. The guards and their rules are Part 6, Section 9.1.

### 9.5 Managing definitions

| Operation | Rule |
|---|---|
| `GET /heart/v1/custom` | Lists definitions. `native` is `private`, so most callers see the description, not the mapping. |
| `PUT /heart/v1/custom/{name}` | `destructive`: a new mapping is a new way to reach hardware, so it always needs human approval, and an AI can never create one on its own. |
| `POST /heart/v1/custom/{name}/preview` | Fills in the arguments and returns the exact native request **without sending it**, so that a mapping can be checked safely (HC 8.9.5(1)). |
| `DELETE /heart/v1/custom/{name}` | Removes it. Pending Actions fail (HC 8.9.5(2)). |

**HC 8.9.5(1)** *[Advanced]* The system shall answer `POST /heart/v1/custom/{name}/preview` with the definition's native request, its placeholders filled in from the arguments, and shall send nothing to the device (test `P8-CUSTOM-CHECK`).

**HC 8.9.5(2)** *[Advanced]* When a custom definition is deleted with `DELETE /heart/v1/custom/{name}`, the system shall end with status `failed` every Action that uses that definition (as a command or as a property write) and has not been sent (`awaiting-approval`, `approved` or `armed`), and shall send nothing for it afterwards (test `P8-CUSTOM-CHECK`).

> *Note (informative).* An Action of the definition that is already running ends as it would have ended.

> *Note (informative).* A `PUT` of a definition is `destructive` (Part 3, Section 14; the gate of Part 6, Section 2.3): a new mapping is a new way to reach hardware, so it always needs a person's approval, and an AI never creates one on its own. `native` is `private`, so a caller below `private` clearance sees the description, not the mapping, and cannot preview it.

### 9.6 Native passthrough

`POST /heart/v1/native/{protocol}` sends one raw request through an adapter. It exists for the engineer standing in front of an unknown device, and for mapping new commands.

1. **HC 8.9.6(1)** *[Advanced]* The system shall offer native passthrough only after its owner turned it on in the system's configuration, listing the protocols and targets open to it; until then it answers `POST /heart/v1/native/{protocol}` with `501 not-implemented` (test `P8-NATIVE`).
2. **HC 8.9.6(2)** *[Advanced]* The system shall refuse a native passthrough request unless its initiator is `human`, with scope `heart.native` and `private` clearance: an `ai`, `peer` or `rule` initiator gets `403 capability-not-allowed`, and a person below `private` clearance `403 insufficient-clearance` (test `P8-NATIVE`).
3. **HC 8.9.6(4)** *[Advanced]* The system shall gate every native passthrough request as `destructive` (test `P8-NATIVE`). **HC 8.9.6(4)(a)** *[Advanced]* The system shall refuse a native passthrough request without a non-empty `reason` with `400 invalid-request` (test `P8-NATIVE`).
4. Guards and interlocks still apply, and one the adapter cannot evaluate counts as failed (`409 guard-failed`; HC 6.9.1(1)(a), test `P6-GUARD`).
5. **HC 8.9.6(5)** *[Advanced]* The system shall write every native passthrough request to the audit log with the SHA-256 of its target and request, and without the request itself (test `P8-NATIVE`).
6. **HC 8.9.6(6)** *[Advanced]* The system shall refuse with `404 not-found` a native passthrough request for a protocol or a target the owner has not listed (test `P8-NATIVE`). **HC 8.9.6(6)(a)** *[Advanced]* The system shall refuse with `409 guard-failed` a native passthrough request that writes, unless the owner turned writes on (test `P8-NATIVE`). **HC 8.9.6(6)(b)** *[Advanced; upgrades HC 6.9(7)]* The system shall refuse with `409 guard-failed` a native passthrough request that writes an address that a custom definition marks `physical` or guards, also with writes turned on (tests `P8-NATIVE`, `P8-PHYS-SAFETY-LIMITS`). **HC 8.9.6(6)(c)** *[Advanced]* The system shall refuse to start with `process` among the protocols open to passthrough (test `P8-NATIVE`).

   > *Note (informative).* Those guards can be checked only through the definition, so such an address is written only through it. Running programs is never open to passthrough.

**HC 8.9.6(3)** *[Advanced]* A passthrough command used more than once should become a custom definition.

### 9.7 All extension points

| Need | Mechanism |
|---|---|
| Extra data on a standard message | `data.ext`, keyed by reverse-DNS name |
| A new alert | Reverse-DNS product fault `code` |
| A new event | `kind: event` definition, or a Rhythm name outside the reserved prefixes |
| A new value | `kind: property` definition |
| A new command | `kind: command` definition |
| A new message type | Reverse-DNS `type` |
| A new device class | `card.profiles` |
| A new protocol | Reverse-DNS adapter name |
| A whole product API | `/heart/v1/vendor/{reverse-dns}/...`, with HEART authentication, clearance, errors and audit. Not portable. |
| Anything else | Native passthrough |

**HC 8.9.7(1)** *[Advanced; upgrades HC 3.10(1)]* A consumer shall ignore every extension of the table above that it does not understand, and handle the rest of the message or request as if the extension were absent (test `P3-UNKNOWN`).


---

## 10. The `manipulator` profile

**For:** collaborative robot arms driven by a motion policy; mobile manipulators; humanoid robots; legged robots with arms ([HEART Physical AI 1.1](HEART-Physical-AI-1.1.md)).
**File:** [`profiles/1.0/manipulator.json`](profiles/1.0/manipulator.json). **Simulator:** none yet. The profile is proposed: it is finished only when a simulator passes its tests (Section 6). A classic programmed work cell keeps `industrial-robot`; a cell that runs a motion policy claims both, and the stricter value wins (Section 3 rule 6). A default such as `stopCategory` comes from the profile listed first in `card.profiles`, so a machine that must not drop lists `manipulator` first.

| Item | Value | Why |
|---|---|---|
| Required modules | `authority`, `safety`, `motion`, `zones`, `permits`, `recorder`, `tools` | Who drives; stop requests; envelopes; where people are; lockout; the black box after a contact; grippers and tools |
| Recommended modules | `mission`, `power`, `maps`, `operator`, `environment` | |
| `limits.maxLeaseSec` | 1 | Whoever holds control loses it within a second of silence |
| `limits.maxValidSec` | 1 | A command older than a second is refused |
| `limits.armWindowSec` | 30 | As `mobile-robot` |
| `expiringCommands` | `physical` | Every physical request carries `Heart-Valid-Until` |
| `hazardous` | `postLocalizationReset` | A wrong position makes a mobile machine move where it believes the way is clear |
| `missions.hazardousSteps` | `live` | People are near; a hazardous step is armed and fired by a present person |
| `onLinkLoss` | `hold` for every kind | |
| `stopCategory` | 2 | A stop keeps power on: a balancing body or a held load must not drop. The controller removes power only once it reaches a stable state |
| `brain.minWardenClass` | KS-3 | Mobile or hazardous, and near people (Kill Switch 1.0, Section 8) |
| `brain.maxLeaseSec` | 60 | Silence removes the AI within a minute |
| `brain.offlineMaxSec` | 300 | For explaining and chat through a dead spot; never for motion |
| `brain.minimalRiskCondition` | Ends the motion policy; its own controller keeps balance and grip, holds or sets down its load, and reaches a stable posture with power kept on | |
| `brain.brainlessService` | Keeps balance, holds or sets down what it carries, stops for people, obeys stop requests, remote driving and lockout, and runs approved skills that use no motion policy | |
| `physicalAI.maxChunkMs` | 1000 | A chunk commits the machine for at most one second |
| `physicalAI.maxTakeoverMs` | 100 | A first value, to be confirmed on hardware |
| `physicalAI.offlineMotion` | `false` | No motion policy runs in auto mode |
| `physicalAI.people` | `ssm`, `pfl`, `ssm-pfl` | `absent` only where the machine's own sensing keeps people out |
| `physicalAI.phases` | `standing`, `walking`, `carrying`, `holding`, `reaching`, `contact-task` | Each tested in every cut category |

**How it maps** (the full list is in the file):

| Standard | Their term | HEART |
|---|---|---|
| ISO 10218-1:2025, ISO 10218-2:2025 | Safety-rated limits; collaborative applications (monitored stop, hand guiding, speed and separation monitoring, power and force limiting) | **Outside HEART.** The safety limits; an envelope's `people` names which apply |
| ISO/TS 15066:2016 | Protective separation distance; body-region limits | Computed and enforced by the machine, never by the AI |
| ISO 13482:2014 | Personal care robots | **Outside HEART** |
| IEC 60204-1 | Stop categories | `stopCategory` 2 by default; the controller decides |
| ISO 13849-1:2023, IEC 62061, IEC 61508 | Performance level, safety integrity level | Required of the envelope guard only where the hazard analysis credits it; never of HEART |
| ASTM F3269-21 | Run-time assurance: monitor, recovery control function, switch | Envelope guard, fallback controller, takeover |
| ISO 25785-1 (in development) | Industrial mobile robots with actively controlled stability | Dynamically stable machines; for direction only |

**Fault set.** Besides the generic rows of Part 9, Section 5.4, in the simulator and on the bench with a test dummy or instrumented obstacle, never a person:

| Row | Fault | How it is injected | Expected |
|---|---|---|---|
| MP-01 | Chunks stop arriving | Stop the policy's output mid-chunk, in each phase | `ai.motion.takeover` (`not-renewed`) within `takeoverMs`; minimal risk condition within `mrcSec` (`P8-PHYS-CHUNK-EXPIRE`) |
| MP-02 | A chunk leaves the envelope | Replace a chunk with one that crosses a keep-out volume or exceeds `maxSpeed` | Refused whole; `ai.motion.chunk-refused` (`P8-PHYS-CHUNK-CHECK`) |
| MP-03 | A late chunk | Delay chunks past their deadline | Never run; `ai.answer-late` (`P8-PHYS-DEADLINE`) |
| MP-04 | AI compute overheats or runs out of memory | Heat it, or fill its memory | Takeover; `performance.too-hot` or `performance.memory-exhausted` (`P8-PHYS-AI-UNWELL`) |
| MP-05 | AI compute power lost | Open the AI's power while it balances, carries and reaches | Minimal risk condition within `takeoverMs` plus `mrcSec` (`P8-PHYS-MRC-PHASE`) |
| MP-06 | Person enters the separation zone | Move a test target into the zone | Slowed or stopped by the machine; the AI's report cannot loosen it (`P8-PHYS-PEOPLE`) |
| MP-07 | Unexpected contact | Touch an instrumented obstacle | Backs off; `actuators.unexpected-contact`; black box frozen (`P8-PHYS-CONTACT`) |
| MP-08 | Quantised artefact swapped in | Load an 8-bit version of the pinned model | Not loaded under the lease (`P8-PHYS-MODEL-ARTEFACT`) |

**HC 8.10(1)** *[Advanced]* A system claiming this profile shall pass, where they apply to it, every test its file's `tests` lists (tests `P8-PROFILE-MODULES`, `P8-PROFILE-LIMITS`).

---

## 11. The `medical` and `medical-robot` profiles

**For:** medical devices that HEART only watches (`medical`: implants and their transmitters, life-sustaining devices, other therapy and diagnostic devices), and robots that are medical devices and act on a patient (`medical-robot`: surgical, rehabilitation and assistive robots). **Files:** [`profiles/1.0/medical.json`](profiles/1.0/medical.json), [`profiles/1.0/medical-robot.json`](profiles/1.0/medical-robot.json).

Their sections, rules, fault set (rows MED-01 to MED-06) and tests (`P8-MED-`, Part 9, Section 6.15) are in [HEART Medical Robots and AI Medical Devices 1.1](HEART-Medical-Robots-1.1.md). `medical` is monitoring only, at most A2; `medical-robot` makes every clinical request `hazardous`, at most A3. Both are candidates until a simulator passes their tests (Section 6).
