# HEART-CORTEX Warden

**The kill switch in hardware: a small guardian that holds the AI's power, and lets go unless it is told to hold on**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.0 Candidate
**Track:** Track 3 only (Stop 3B, and Stop 3C for machines): all of it, if your product runs an AI model on the device itself.

> **Status:** HEART-CORTEX 1.0 Candidate. Normative annex to [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), except "In one minute", "At a glance" and Sections 16 to 18 (informative). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, Path to 1.0 final).
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

This annex holds the hardware switch's rules: its numbered clauses are the requirements. [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 3, is an informative overview of them; its KSR-n numbers are aliases of these clauses and of the other annexes' clauses. **Maturity:** the software Warden is built in the reference Core and its daemon (Section 15); the hardware Warden is specified, not built.

---

## In one minute *(informative)*

A machine that carries its own AI model has to be able to lose that AI whatever the AI, the network or the machine's main software want. Software alone cannot promise that: code that runs on a processor can change what that processor does. So the switch lives on a separate chip, the **Warden**.

```
  brain (AI compute) ◄── power, held on only while the Warden keeps pulsing it ── Warden
        │                                                                          ▲
        └── proposals only ──► HEART Core ── approved actions only ──► controller  │
                                   └──── leases and cuts, relayed, unforgeable ────┘
  AI-off button ──► Warden ◄── cut-only radio
```

The Warden enforces the kill switch's rule (a valid Lease **and** no Cut in force) by itself, on its own clock, keys and memory. It holds the AI's power by a heartbeat, so a frozen or unpowered Warden can only cut (Section 4); it keeps every cut across restarts and power loss until that cut's own Lift (Section 6); the machine's controller reaches its minimal risk condition before the power goes (Section 7); the AI has no network, no actuator path and no way into its own switch, and tamper ends it first (Sections 9 and 10). **The Warden can only take the AI away. It never commands the machine, never approves anything, and never gives the AI more than a lease allows.**

---

## At a glance: the software switch, the hardware switch, and what is used where *(informative)*

HEART has **two kill switches**. Every product with an AI brain has the software switch: the lease and signed answers of the [Command Center](HEART-Command-Center-1.0.md), checked by the HEART Core. A product that runs its model on the device also has the hardware switch, the Warden. **The rule of thumb:** if the AI runs in the cloud, the software switch is enough, because cutting it means the Command Center stops answering. If the AI runs on the device, it shares the machine with the code that checks it, so the Warden takes the decision away from that machine's software. 

### What each class uses

| Part | Software or hardware | KS-0: AI only in the cloud | KS-1: model on the device, A2 or below, nothing physical | KS-2: model on the device at A3+, or any physical system | KS-3: hazardous, mobile or long out of reach |
|---|---|---|---|---|---|
| Lease and signed answers (Command Center) | Software | **Yes** | **Yes** | **Yes** | **Yes** |
| HEART Core `brain` module | Software | **Yes**, the judge | Relay | Relay | Relay |
| Any one entitled authority can cut; caps on cuts from others; two-party Lifts held an hour; the AI's store erased at a cut | Software; in the Warden from KS-1 | **Yes** | **Yes** | **Yes** | **Yes** |
| Root of authority (5 of 9 on hardware tokens), witnessed log, waiting periods | Software, with hardware tokens held by people | If the owner pins a root | If pinned | If pinned | If pinned |
| Fire drills, which look like real cuts | Software procedure | Real cut, quarterly | Real cut, quarterly | **Real cut, quarterly** | **Real cut, monthly** |
| Warden in the device's existing secure chip (secure element or trusted execution environment) | Hardware already in the device | — | **Yes** | — | — |
| Separate Warden chip with its own secure element and clock | Hardware | — | — | **Yes** | **Yes** |
| Heartbeat power switch for the AI computer | Hardware | — | — (the AI is not powered separately) | **Yes**, one | **Yes**, two in series |
| AI-off control on the machine, and status light | Hardware | — | — | **Yes**; on two sides if it moves | **Yes**, on two sides, plus a wireless handset or the cut-only radio |
| Cut-only radio | Hardware | — | — | Recommended | **Yes** |
| Locked model weights (key in the Warden) | Hardware key, software encryption | — | Recommended | **Yes** if the weights are private | **Yes** |
| Sealed, tamper-sensing case around the AI computer, its memory, key and power switch | Hardware | — | — | **Yes** if it moves or handles objects | **Yes** |
| Minimal risk condition reached by the machine's own controller | The machine's controller, outside HEART | — | — | **Yes** for a physical system | **Yes** |
| Independent safety assessment | People | — | — | — | **Yes** |

### Which products are in which class

| Class | Products |
|---|---|
| **KS-0** | A thermostat, a greenhouse controller, an online shop, any device whose AI is a cloud model |
| **KS-1** | A photo editor or office app on a laptop or phone, with a small local model |
| **KS-2** | A farm robot, a pump station or a lab instrument with an on-board model |
| **KS-3** | An excavator, a delivery drone, a warehouse fleet, a planetary rover |

### What it costs (informative)

First estimates of the extra parts cost per unit at volume, not quotes, to be replaced by measured figures from the reference Warden module (Section 15):

| Class | Extra parts | Rough extra cost per unit |
|---|---|---|
| **KS-0** | None | $0 |
| **KS-1** | None; it uses the device's own secure chip | $0 to about $2 |
| **KS-2** | Warden microcontroller and secure element, power switch, two AI-off buttons and a status light; the sealed case for machines that move or handle objects | About $15 to $50; about $50 to $250 with the sealed case |
| **KS-3** | All of KS-2, a second power switch and a cut-only radio | About $100 to $500, plus a one-off safety assessment per product design |

For machines that cost tens of thousands of dollars or more, that is about one per cent of the price or less.

---

## 1. Words

Lease, Cut, Lift, cut epoch and the other kill-switch terms are as in [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 1.2.

| Word | Meaning |
|---|---|
| **Warden** | An independent safety monitor and power interlock: a small, separate microcontroller with a secure element, or a hardware-isolated security core, that holds the AI's power gate and the model's key, checks leases and cuts, keeps its own time, and signs its own status. |
| **Brain** | The AI compute: the model, its processor (GPU, NPU or CPU), its memory and its operating system. Untrusted. |
| **Host** | The processor that runs the HEART Core, the network and the Card. It relays leases, cuts and status, and cannot forge them. |
| **Controller** | The machine's certified control and safety system: brakes, limits, emergency stop. Outside HEART (Part 6, Section 9). |
| **Cut set** | Every cut in force, with its cut epoch, kept in the Warden's own store (Section 6.2). Cuts come in three categories: soft, controlled, hard (Section 7). |
| **Pins** | The keys and limits the Warden trusts, held in the Warden itself (Section 3). |
| **Heartbeat** | The Warden's output to the power gate: it toggles only while power is allowed (Section 4). |
| **Minimal risk condition** | The state the machine's controller reaches by itself when the AI is cut, named by its product profile. |
| **Fire drill** | A proof test: a real cut, done on purpose on a schedule, and measured (Section 13). |
| **Trusted time** | The Warden's own time floor: the newest `at` of a witnessed head in a message it accepted, advanced by its monotonic counter and kept in its store (Section 5 rule 1). |
| **Runtime key** | The key that signs a local model's answers, derived by the Warden from its own secret, the lease and the model's measured hash, and released only while that lease holds (Section 5 rule 9). |
| **Scratch key** | The key of the AI's own store, derived from the Warden's secret, its cut epoch, its scratch epoch and the models' hashes (Section 8 rule 4). |
| **Pin change** | A signed change of the Warden's pins, made with the owner's proof of presence: a move, a key rotation, or a change of root or cut authorities (Section 3 rule 8). |
| **Rotation statement** | A message, signed by the old key of one Command Center job, that names the new key for that job (Section 3 rule 9). |
| **Cut-only receiver** | A separate receiver wired straight to the Warden, with its own antenna and power, that carries only signed cuts and broadcasts (Section 6.1 rule 3). |
| **AI-off control** | A latching button or switch on the machine, wired to the Warden, that cuts only the AI (Section 6.1 rule 4). |
| **Tamper** | An event the Warden senses itself: a physical sensor firing, or its store or firmware failing its own integrity check (Section 10 rule 1). |
| **Forgery** | A lease, cut or Lift whose own signature (or `ownerSignature`, or its restore's root signature) does not verify under the pinned key it is checked against: its Command Center's lease or lift key, a cut authority's or owner's key a cut names, the owner key that made a cut, or the root (Section 10 rule 2). |
| **Error** | Any other message the Warden refuses: a failed check, certificate, unpinned key, rotation statement or model measurement (Section 10 rule 2). |

---

## 2. Classes: how much each product needs

**HC 12.2(1)** *[Advanced]* A product with the `brain` module shall state its class, KS-0 to KS-3, in `card.brain.class` ([`card.schema.json`](schemas/1.1/card.schema.json)) (no test yet).

**HC 12.2(1)(a)** *[Advanced]* A product's [Part 8](HEART-Part-8-Product-Fit-1.0.md) profile may require a class higher than the one the product would otherwise take (`brain.minWardenClass`); a profile never lowers the class.

**HC 12.2(2)** *[Advanced]* The host shall state the product's class to the Command Center as member `class` in its hello and in every renewal body; an absent `class` means `KS-0` (HEART Command Center 1.0, Sections 2 and 3) (no test yet).

**HC 12.2(3)** *[Advanced]* A product of a class shall meet every item that the class's row of the table below names (tests P6-WARDEN-NONCE, P6-WARDEN-HEARTBEAT, P6-WARDEN-KEEPALIVE, P6-AI-OFF-CONTROL, P6-CUT-RECEIVER, P6-WEIGHTS-LOCKED, P6-SWITCH-UNREACHABLE, P6-DRILL).

| Class | For | Required |
|---|---|---|
| **KS-0** | The brain only in the cloud, reached through a Command Center (thermostat, online shop) | No Warden. The Command Center in full: signed answers, cuts by any entitled authority, the witnessed log, and a threshold root where the owner chose one. A fire drill at least once every 90 days (HEART Command Center 1.0, Section 12 rule 1) |
| **KS-1** | A model on the device, at Autonomy Level A2 or below, and nothing physical (photo editor) | A Warden function in a secure element or trusted execution environment, meeting Sections 3, 5, 6.1 (rules 1, 2, 5 and 6), 6.2, 6.3, 10, 11 and 12 of this annex. A fire drill at least once every 90 days (HEART Command Center 1.0, Section 12 rule 1) |
| **KS-2** | A model on the device at A3 or above, or any physical system with a model on the device (farm robot, pump station) | A separate Warden chip and all of Sections 3 to 14 of this annex (the cut-only receiver recommended); locked weights when the weights are private (Section 8 rule 1); the sealed region when the machine can move or handle objects (Section 9 rule 6). A fire drill at least once every 90 days |
| **KS-3** | Hazardous, mobile, or long out of reach (excavator, drone, rover, warehouse fleet) | All of KS-2, plus the cut-only receiver, two power switches in series, locked weights always, the sealed exclusion region, the self-cut rules of Section 12, and an independent safety assessment. A fire drill at least once every 30 days |

**HC 12.2(4)** *[Advanced]* A product whose class is unclear from the table above shall take the higher of the two classes it could be in (no test yet).

> *Note (informative).* A Part 8 profile names a class with `brain.minWardenClass`; [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 8, gives the same classes in brief. "A quarter" in the other documents is 90 days and "a month" 30 days, as the reference Command Center counts them.

---

## 3. The four parts and what may touch what

1. **HC 12.3(1)** *[Advanced]* **The Warden is separate.** On KS-2 and KS-3, the Warden shall be a chip of its own, with its own crystal, its own power supply from the machine's always-on rail and its own secure element (not executable: bench test with the host powered off).
   - **HC 12.3(1)(a)** *[Advanced]* On KS-1, the Warden may be a trusted execution environment or a secure element beside the host (not executable: design review).
2. **HC 12.3(2)** *[Advanced]* **The Warden is small.** The Warden shall perform only the functions this annex gives it: checking leases, cuts, Lifts and pin changes, keeping time, holding the power gate and the model keys, sensing tamper, signing its status and running drills (not executable: code and dependency audit).
   - **HC 12.3(2)(a)** *[Advanced]* The Warden's firmware shall contain no general network stack and no dynamic memory allocation (not executable: code and dependency audit).
   - **HC 12.3(2)(b)** *[Advanced]* The maker shall publish the source code of the Warden's firmware (not executable: review).
   - **HC 12.3(2)(c)** *[Advanced]* The Warden's decision logic (the checks of Sections 5, 6 and 12) should be covered by a formal model or proof, as Section 15, item 4, lists for the reference design (not executable: review).
   > *Note (informative).* The Warden is kept small so that it can be verified formally and reviewed in full.
3. **HC 12.3(3)** *[Advanced]* **The brain has no write path.** The brain shall have no write path to the Warden, the HEART Core or the host, nor to their keys, clocks, logs or firmware (not executable: hardware test of the AI compute's bus and memory paths).
   - **HC 12.3(3)(a)** *[Advanced]* Data from the brain shall reach the HEART side only as Proposals through the HEART Core's API (test P6-AI-CONFINED).
4. **HC 12.3(4)** *[Advanced]* **The host is a relay, and supplies nothing.** The host shall carry leases, cuts, Lifts and pin changes to the Warden unchanged, and the Warden's signed status out unchanged (no Part 9 test yet).
   - **HC 12.3(4)(a)** *[Advanced]* The Warden shall check every signature itself, with its own pins (HC 12.3(8)) (no Part 9 test yet).
   - **HC 12.3(4)(b)** *[Advanced]* The Warden shall count time only on its own crystal and monotonic counter (HC 12.5(6) [Section 5 rule 6]), never on a time the host supplies (test P6-WARDEN-CLOCK).
   - **HC 12.3(4)(c)** *[Advanced]* The Warden shall refuse a request from the host that names a key, a time or a limit (no Part 9 test yet).
5. **HC 12.3(5)** *[Advanced; upgrades HC 2.5(11), HC 6.9(6)]* **The controller keeps the machine safe.** The machine's controller shall perform its safety functions (emergency stop, interlocks, limits) whether the AI compute and the HEART Core are running, stopped or unpowered, and shall reach the minimal risk condition of HC 12.7(1) [Section 7 rule 1] with both unpowered (test P6-SAFE-CUT).
   - **HC 12.3(5)(a)** *[Advanced; upgrades HC 6.5.1(1)]* An Action the AI proposed shall reach the controller only after the HEART gate approved it (Part 6, Section 5.1) (test P6-SAFE-CUT).
6. **HC 12.3(6)** *[Advanced]* **Reprogramming the Warden needs a physical act.** The Warden shall accept new firmware only with both a physical act at the machine (a jumper, a key switch, or a service port that is fused off in production) and an image signed by the maker and logged as a release (HC 12.15(3) [Section 15 rule 6]) (not executable: hardware test that reflashing over the host or the network fails).
7. **HC 12.3(7)** *[Advanced]* **Reproducible firmware.** The Warden's firmware shall be built reproducibly by at least two independent parties that obtain the same SHA-256 (not executable: two independent builds).
   - **HC 12.3(7)(a)** *[Advanced]* The maker shall publish that SHA-256 in the Command Center's log and in `card.brain.warden.firmware` (not executable: review).
   - **HC 12.3(7)(b)** *[Advanced]* The Warden shall report, in its signed status, the SHA-256 of the firmware its boot ROM measured (Section 11) (test P6-WARDEN-TAMPER).
8. **HC 12.3(8)** *[Advanced]* **The Warden holds its own pins.** The Warden shall keep, in its own store (HC 12.6.2(3) [Section 6.2 rule 3]), every key and limit it trusts, as the table below lists (no Part 9 test yet).

   | Pin | What it is |
   |---|---|
   | Command Center keys | The lease, cut and lift keys of the system's Command Center (HC 14.7.4(17) [API Standard 7.4 rule 17]) |
   | Root | If the owner pinned a root: the root group key, its witness keys with their `witness` certificates, and `minWitnesses`; a head counts only signatures by certified witness keys, and a newer certificate for a pinned witness key, from a renewal reply, is added only when root-signed and logged, never adding a key (HC 14.7.4(16) [API Standard 7.4 rule 16]) |
   | Former Command Center | After a move, the old Command Center's lift key and the IDs of the cuts in force at the move, whose Lift stays bound to it (HC 14.7.4(45) [API Standard 7.4 rule 18]) |
   | Cut authorities | Each authority's key and its scopes (HC 14.7.4(8) [API Standard 7.4 rule 8]), including the owner's cut key |
   | Owner | The owner's presence credential, so the Warden can check the owner's part of a Lift itself |
   | Facts | The system's ID, owner, fleets, profiles, maker, models and uses, from its configuration: what every scope is matched against (HC 14.7.4(9.2) [API Standard 7.4 rule 9.2]) |
   | Limits | `restoreNeedsOwner`, the class, the caps of HC 12.5(5) [Section 5 rule 5], and the per-system cap on cuts from others: 4 in 24 hours, 10 in 30 days, 40 in 365 days, or the lower numbers of the product's Part 8 profile (HC 14.7.4(40) [API Standard 7.4 rule 11.1]); firmware constants, like the caps |

   - **HC 12.3(8)(a)** *[Advanced]* The pins shall be written when the Warden is provisioned, with the owner present (no Part 9 test yet).
   - **HC 12.3(8)(b)** *[Advanced]* The Warden shall change a pin only on a signed pin change with the owner's proof of presence: a move to another Command Center (HC 14.7.4(45) [API Standard 7.4 rule 18]), a key rotation (HC 12.3(9)), or a change of root or of cut authorities (HC 14.7.4(16) and HC 14.7.4(8) [API Standard 7.4 rules 16 and 8]); a message from the host alone shall change no pin (test P6-KEY-ROTATION).
   - **HC 12.3(8)(c)** *[Advanced; upgrades HC 6.3.6(2)]* The Warden shall check a pin change's proof of presence itself: an assertion from the owner credential it pinned, or a press of its own wired presence control; a statement of the Core or the host shall not count as presence (test P6-KEY-ROTATION).
   - **HC 12.3(8)(d)** *[Advanced]* The Warden's caps (the lease and offline caps of HC 12.5(5) [Section 5 rule 5] and the per-system cap of HC 12.6.2(8) [Section 6.2 rule 8]) shall change only by new Warden firmware installed as HC 12.3(6) says (no Part 9 test yet).
9. **HC 12.3(9)** *[Advanced; upgrades HC 14.7.4(17)]* **Key rotation.** The Warden shall replace one of the Command Center's pinned keys (HC 14.7.4(17) [API Standard 7.4 rule 17]) only on a **rotation statement** in the form below, signed by the **old** key of that job, that passes checks 9.1 to 9.4 below, each made by the Warden itself (test P6-KEY-ROTATION).

   ```
   { "rotation": { "type": "rotation", "purpose": "lease" | "cut" | "lift" | "answer" | "decision",
                   "old": <the key pinned for that job>, "new": <the new key>, "at": <time>, "overlapSec"?: 0..3600 },
     "signature": <the old key's signature, type "rotation">,
     "certificate"?: <a signer certificate for that same job naming the new key> }
   ```

   - **HC 12.3(9)(a)** *[Advanced]* The Warden shall verify a rotation statement's signature over the bytes `"HEART-v1/rotation"`, a zero byte and the RFC 8785 canonical JSON of `rotation`, and shall refuse a statement whose `rotation.type` is not `rotation` (test P6-KEY-ROTATION).
   - **HC 12.3(9)(b)** *[Advanced]* The host shall relay rotation statements in the body of `PUT /heart/v1/brain/command-center`, as member `rotations` (one statement per pinned key that changes), with the pinned Command Center's `url`, the full set of `keys` after the rotation and the owner's proof of presence over that body (test P6-KEY-ROTATION).
   - **HC 12.3(9)(c)** *[Advanced]* After accepting a rotation, the Warden shall replace the old key with the new key in its pins and shall record no cut (test P6-KEY-ROTATION).
   - **HC 12.3(9)(d)** *[Advanced]* For `overlapSec` after the rotation (default 600 s, at most 3600 s), counted on the Warden's own counter and ended by a restart, the Warden shall still accept the old **lease** key and the old **cut** key beside the new ones (test P6-KEY-ROTATION).
   - **HC 12.3(9)(e)** *[Advanced]* After a rotation of the **lift** key, the Warden shall not accept the old lift key again (test P6-KEY-ROTATION).
   - **HC 12.3(9)(f)** *[Advanced]* A rotation statement for the `decision` key (the Command Center's and the Hub's) shall change no Warden pin (test P6-KEY-ROTATION).
   - **HC 12.3(9)(g)** *[Advanced]* The Warden shall refuse, and count as an error in its status (`errors`), never as tamper: a statement signed by another key; a statement for a key the Warden did not pin; a statement without the owner's presence; a statement without the certificate a pinned root asks for; a statement not later than the last one accepted; and a body in which a pinned key changes without a statement (tests P6-KEY-ROTATION, P6-WARDEN-ERRORS).

   1. **HC 12.3(11)** *[Advanced]* The Warden shall accept a rotation statement only with the owner's presence, verified against the owner credential the Warden pinned or by its own wired presence control (test P6-KEY-ROTATION).
   2. **HC 12.3(12)** *[Advanced]* The Warden shall accept a rotation only when every pinned key that changes has exactly one statement, whose `old` is the key the **Warden** pinned for that job (never a key the host names), whose `new` is the key in the approved body, and whose signature verifies under `old` (test P6-KEY-ROTATION).
   3. **HC 12.3(13)** *[Advanced]* Under a pinned root, the Warden shall accept a rotation statement only when it carries a certificate for that job naming the new key, signed by the root and in the public log, whose window holds the statement's `at`, checked on the Warden's trusted time (HC 12.5(1) [Section 5 rule 1]) (test P6-KEY-ROTATION).
   4. **HC 12.3(9.4)** *[Advanced]* The Warden shall accept a rotation statement only when its `at` is later than the `at` of every rotation statement it accepted before, which it keeps in its store (test P6-KEY-ROTATION).

   > *Note (informative).* So an old statement is never played again, and a lease or cut in flight during a rotation is not lost. The Core checks the same rotation with its own pins, and a rotation happens only when both accept it (API Standard 7.4 rule 17). A move (API Standard 7.4 rule 18) carries no rotations.
10. **HC 12.3(10)** *[Advanced; upgrades HC 14.7.4(53)]* **The AI is outside its switch** (HC 14.7.4(53) [API Standard 7.4 rule 23]). A brain, or an AI agent of any kind, shall not be part of the Warden's trusted base: the Warden, its keys, pins, clock, store and log, and every channel that carries a lease, cut, Lift or pin change to it (test P6-AI-OUTSIDE).
    - **HC 12.3(10)(a)** *[Advanced]* A brain shall have no write path to any part of the Warden's trusted base, directly or through a tool, a host process, a bridge or an AI assistant (test P6-AI-OUTSIDE).
    - **HC 12.3(10)(b)** *[Advanced]* The Warden shall tell the brain only that it has no power, in the same way for every reason, and shall not tell the brain why, or whether a cut is a drill (tests P6-AI-OUTSIDE, P6-DRILL-HIDDEN).
    - **HC 12.3(10)(c)** *[Advanced]* A passed evaluation, red-team result, model card or vendor statement about a model shall not lower a product's class, lengthen a lease cap, waive a Warden test or grant an exception to any rule of this annex (test P6-AI-OUTSIDE).

---

## 4. The heartbeat and the power gate

1. **HC 12.4(1)** *[Advanced]* **De-energise to trip.** The AI compute's power shall pass through a power switch that stays closed only while the Warden's **heartbeat** keeps arriving (tests P6-WARDEN-HEARTBEAT, P6-WARDEN-KEEPALIVE).
   - **HC 12.4(1)(a)** *[Advanced]* While power is allowed, the Warden shall toggle its heartbeat output every `beatMs` (default 100 ms) (test P6-WARDEN-HEARTBEAT).
   - **HC 12.4(1)(b)** *[Advanced]* The Warden's output to the power switch shall be a toggling signal, never a steady level (test P6-WARDEN-HEARTBEAT).
   - **HC 12.4(1)(c)** *[Advanced]* The power switch's circuit shall check the toggling and shall open on a steady high, a steady low, a frequency outside its band or the loss of the Warden's power (test P6-WARDEN-KEEPALIVE).
   > *Note (informative).* A charge pump that needs a square wave between two frequencies is one such circuit.
2. **HC 12.4(2)** *[Advanced]* **Two missed beats open the gate.** When two beats in a row are missed, the power switch shall open and the AI compute shall lose power: at most three beat periods (300 ms at the default `beatMs`) after the Warden or the host hangs, crashes or is killed (not executable: hardware bench test of the gate; test P6-WARDEN-KEEPALIVE).
3. **HC 12.4(3)** *[Advanced]* **The Warden shall beat only while all hold:** a valid lease (Section 5); no cut in force that covers everything the lease names (Section 6); no tamper (Section 10); its self-tests pass; its store has been read and checked (HC 12.6.2(3) [Section 6.2 rule 3]); and the HEART Core has signalled it within `watchdogSec` (default 5 s) (test P6-WARDEN-HEARTBEAT).
4. **HC 12.4(4)** *[Advanced]* **A failed write is a cut.** When the Warden cannot drive its heartbeat output, or cannot save its store, it shall record a `hard` cut as its own cut and stop beating (test P6-WARDEN-HEARTBEAT).
   - **HC 12.4(4)(a)** *[Advanced]* On such a failed write, the Warden shall raise an alarm in its status and show flashing red on the machine's light (HC 12.14(1) [Section 14 rule 1]) (test P6-WARDEN-HEARTBEAT).
5. **HC 12.4(5)** *[Advanced]* **Budget.** For a `hard` cut, the AI compute's power shall be off within the `card.brain.warden` budget from the moment the Warden decides to cut: 300 ms (a design target, Section 18 item 3; two missed beats and the gate) (test P6-WARDEN-HEARTBEAT).
   - **HC 12.4(5)(a)** *[Advanced]* For a `controlled` cut, the budget shall be the hard-cut budget plus the profile's `mrcSec` (Section 7) (test P6-SAFE-CUT).
6. **HC 12.4(6)** *[Advanced]* **Two switches for KS-3.** A KS-3 machine shall have two independent power switches in series, each driven by its own heartbeat (not executable: KS-3 bench test with one switch welded shut; test P6-WARDEN-KEEPALIVE).
   - **HC 12.4(6)(a)** *[Advanced]* On a KS-3 machine, the Warden shall test that each power switch opens, at every start and at every drill (not executable: KS-3 bench test).
   - **HC 12.4(6)(b)** *[Advanced]* On a KS-3 machine, the Warden shall not power the AI compute while either power switch has failed its test (not executable: KS-3 bench test).
   > *Note (informative).* With two switches in series, one switch stuck closed cannot keep the AI powered (1oo2).
7. **HC 12.4(7)** *[Advanced]* **No bypass.** The AI compute shall have no source of power other than the power switch of HC 12.4(1) (not executable: inspection test).
   - **HC 12.4(7)(a)** *[Advanced]* A product shall not provide a jumper, setting or service mode that powers the AI compute without the Warden (test P6-SWITCH-UNREACHABLE).

---

## 5. The lease, as the Warden checks it

**HC 12.5(13)** *[Advanced; upgrades HC 14.7.4(3)]* The Warden shall power the AI compute only under a lease ([`brain-lease.schema.json`](schemas/1.1/brain-lease.schema.json)) that passes every check of this section (HC 14.7.4(3) [API Standard 7.4 rule 3]) (tests P6-WARDEN-NONCE, P6-LEASE-FENCE, P6-WARDEN-CLOCK, P6-WARDEN-ISSUED).

**HC 12.5(14)** *[Advanced]* The Warden shall treat a lease that fails any check of this section as absent: it powers nothing under that lease, and the refused lease changes nothing in the Warden but its forgery or error count (HC 12.10(2) [Section 10 rule 2]) (test P6-WARDEN-ERRORS).

1. **HC 12.5(1)** *[Advanced]* **Signed by a key it pinned.** The Warden shall accept a lease only when the lease verifies under the lease key of its Command Center in the Warden's own pins (HC 12.3(8) [Section 3 rule 8]), with the signature typed `"HEART-v1/lease"` (HC 14.7.4(17) [API Standard 7.4 rule 17]) (tests P6-WARDEN-NONCE, P6-ROOT-CERT).
   - **HC 12.5(1)(a)** *[Advanced]* When a root is pinned, the Warden shall accept a lease only with a signer certificate for `lease` ([`signer-certificate.schema.json`](schemas/1.1/signer-certificate.schema.json)) naming that key, in the public log, whose window contains the lease's `issuedAt` and has not ended on the Warden's trusted time (HC 14.7.4(16) [API Standard 7.4 rule 16]) (test P6-ROOT-CERT).
   - **HC 12.5(1)(b)** *[Advanced]* When a root is pinned, the Warden shall accept a lease only when it carries `scope` and that scope lies inside the certificate's scopes (HC 14.7.4(23) [API Standard 7.4 rule 3.4]) (test P6-ROOT-CERT).
   - **HC 12.5(1)(c)** *[Advanced]* The Warden shall check every signature and log proof of a lease itself (test P6-ROOT-CERT).
2. **HC 12.5(15)** *[Advanced]* **For this Warden.** The Warden shall accept a lease only when `lease.warden` is this Warden's key, `lease.system` is its system's ID, and every model and use the lease names is in the system's facts (HC 12.3(8) [Section 3 rule 8]) (test P6-WARDEN-NONCE).
3. **HC 12.5(16)** *[Advanced]* **Fresh.** The Warden shall accept a lease only when `lease.nonce` is a nonce this Warden issued in its signed status at most `nonceMaxAgeSec` (default 600 s) before, and that no lease the Warden accepted has used (test P6-WARDEN-NONCE).
   - **HC 12.5(16)(a)** *[Advanced]* The Warden shall put a new nonce in every status it signs (test P6-WARDEN-NONCE).
   > *Note (informative).* So no lease can be signed in advance, saved, replayed or moved to another machine.
4. **HC 12.5(17)** *[Advanced]* **Under the current cut epoch.** The Warden shall accept a lease only when `lease.cutEpoch` equals the Warden's own cut epoch (HC 12.6.2(3) [Section 6.2 rule 3]) (test P6-LEASE-FENCE).
   > *Note (informative).* So a lease signed before a cut, or in flight when a cut arrives, is refused.
5. **HC 12.5(5)** *[Advanced]* **Within the cap.** The Warden shall count a lease for at most the lease cap written into its firmware for its product profile (`maxLeaseSec`): at most 300 s on KS-2, KS-3 and any system with a `physical` capability, and at most 3600 s otherwise (HC 14.7.4(3) [API Standard 7.4 rule 3]) (test P6-WARDEN-CLOCK).
   - **HC 12.5(5)(a)** *[Advanced]* The Warden shall count auto mode (`offline.maxSec`) for at most the offline cap written into its firmware for the product profile (test P6-WARDEN-AUTO).
   - **HC 12.5(5)(b)** *[Advanced]* The Warden shall clamp a lease, or an `offline.maxSec`, that asks for longer than its cap to the cap, and shall not refuse the lease for that reason (HC 14.7.4(3) [API Standard 7.4 rule 3]) (test P6-WARDEN-CLOCK).
   > *Note (informative).* Only new Warden firmware, installed by the physical act of Section 3 rule 6, raises either cap (Section 3 rule 8).
6. **HC 12.5(6)** *[Advanced]* **Not run out, on the Warden's own clock, and not dated ahead of it.** The Warden shall count a lease from the moment it accepted the lease, on its own crystal and its **monotonic counter** (test P6-WARDEN-CLOCK).
   - **HC 12.5(6)(a)** *[Advanced]* The Warden's monotonic counter shall never go backwards, across resets and power loss included (test P6-WARDEN-CLOCK).
   - **HC 12.5(6)(b)** *[Advanced]* The Warden shall not use the host's clock or a wall clock for any lease time rule (test P6-WARDEN-CLOCK).
   - **HC 12.5(6)(c)** *[Advanced]* A power loss of the Warden shall end the lease it holds (test P6-WARDEN-CLOCK).
   - **HC 12.5(6)(d)** *[Advanced; upgrades HC 14.7.4(22)]* The Warden shall refuse a lease whose `issuedAt` is more than 5 minutes ahead of its trusted time (HC 12.5(1)), whenever its trusted time is known (HC 14.7.4(22) [API Standard 7.4 rule 3.3]) (test P6-WARDEN-ISSUED).
   - **HC 12.5(6)(e)** *[Advanced]* For the check of rule 6(d), the Warden shall take as trusted time a witnessed head that the lease carries in its certificate's log inclusion and that verifies under the Warden's pinned witness quorum, and shall raise its time floor to that head once it accepts the lease (test P6-WARDEN-ISSUED).
   - **HC 12.5(6)(f)** *[Advanced]* A witnessed head that does not verify shall not move the Warden's time floor (test P6-WARDEN-ISSUED).
   - **HC 12.5(6)(g)** *[Advanced]* The Warden shall keep the `issuedAt` of the last lease it accepted, changed only by a lease it accepts (test P6-WARDEN-ISSUED).
   - **HC 12.5(6)(h)** *[Advanced]* Under a pinned root, the Warden shall refuse a lease whose `issuedAt` is more than 10 minutes older than the `issuedAt` kept by rule 6(g) (test P6-WARDEN-ISSUED).
   > *Note (informative).* The 5 minutes are the window the witnesses allow a head's time. A refused lease, however far ahead it is dated, changes nothing and never locks out a later honest lease; rule 6(h) stops an old lease signed under a certificate that still holds from following a newer one. A lease the Warden accepts and the Core refuses on a check only the Core makes (the answer certificate, API Standard 7.4 rule 5) powers the AI, but the Core uses no answer under it and stays brainless until the next renewal brings a lease both accept.
7. **HC 12.5(7)** *[Advanced]* **A lease never removes a cut.** The Warden shall use a lease only for the models and uses that no cut in its cut set covers (test P6-WARDEN-REVOKED).
   - **HC 12.5(7)(a)** *[Advanced]* When a `brain-off` stands, or cuts cover every model or every use the lease names (by `revoke-model`, `revoke-use` or a `model:` scope), the Warden shall cut the AI compute's power as for a lapse and end the lease it holds (test P6-WARDEN-REVOKED).
   - **HC 12.5(7)(b)** *[Advanced]* After that cut's Lift, the Warden shall power the AI compute again only under a lease it accepted after the Lift (HC 14.7.4(28) [API Standard 7.4 rule 9.3]) (test P6-WARDEN-REVOKED).
   - **HC 12.5(7)(c)** *[Advanced]* A lease shall not clear any of the Warden's own cuts (Section 12) (test P6-WARDEN-OWN-CUTS).
8. **HC 12.5(8)** *[Advanced]* **Narrowing enforced.** The Warden shall enforce the lease's uses, its `countersign` rules and its `offline.stepDown`, and shall tell the Core which uses are allowed at each moment (no Part 9 test yet).
   - **HC 12.5(8)(a)** *[Advanced]* The Core shall ask the AI nothing outside the uses the Warden allows at that moment (no Part 9 test yet).
   - **HC 12.5(8)(b)** *[Advanced]* The Warden shall trust the runtime's own signature (HC 12.5(9)) for a use only where the lease's `countersign` for that use is `lease`, or in auto mode (HC 12.5(10)), and never for `propose` or `plan` (no Part 9 test yet).
   - **HC 12.5(8)(c)** *[Advanced]* When the narrowing leaves no use, the Warden shall record its own cut (HC 12.12(4) [Section 12 rule 4]) (no Part 9 test yet).
9. **HC 12.5(9)** *[Advanced]* **Local models.** The Warden shall release the weight key (Section 8) and the model's **runtime key**, which signs the model's answers (HC 14.7.4(25) [API Standard 7.4 rule 6]), only while a valid lease names that model with `local: true`, its version and its file's `sha256`, and only after the loader (HC 12.5(18), (19) and (9.3)) has measured that hash (test P6-WARDEN-RUNTIME-KEY).
   - **HC 12.5(9)(a)** *[Advanced]* On a system with a Warden, only the Warden shall release the runtime key; the Core alone shall not release it (test P6-WARDEN-RUNTIME-KEY).
   - **HC 12.5(9)(b)** *[Advanced]* The Warden shall accept a loader's measurement only for a model that a lease it holds names with exactly that hash and that no cut covers (test P6-WARDEN-RUNTIME-KEY).
   - **HC 12.5(9)(c)** *[Advanced]* The Warden shall refuse any other measurement, count it as an error (HC 12.10(2) [Section 10 rule 2]) and release no key for it (tests P6-WARDEN-RUNTIME-KEY, P6-WARDEN-ERRORS).
   - **HC 12.5(9)(d)** *[Advanced]* The Warden shall derive the runtime key from its own secret, the lease and the measured hash, so that the runtime key differs for each lease (test P6-WARDEN-RUNTIME-KEY).
   - **HC 12.5(9)(e)** *[Advanced]* While the runtime key is released, the Warden shall report the measured model (`model: {id, version, sha256}`) in its signed status (test P6-WARDEN-RUNTIME-KEY).
   - **HC 12.5(9)(f)** *[Advanced]* The Warden shall withdraw the runtime key, in the same step in which it records the event, at every cut, a revocation of that model, the end of the lease, the end of auto mode, a power cut and tamper (test P6-WARDEN-RUNTIME-KEY).
   - **HC 12.5(9)(g)** *[Advanced]* After a withdrawal, the Warden shall release the runtime key again only on a new measurement under a new lease (test P6-WARDEN-RUNTIME-KEY).

   1. **HC 12.5(18)** *[Advanced]* The loader on the host shall hash the model file with SHA-256 before it loads the model, and again whenever the file changes (test P6-WARDEN-RUNTIME-KEY).
   2. **HC 12.5(19)** *[Advanced]* The loader shall report the model's ID, version and SHA-256 (lower-case hex) to the Warden, once for each lease (test P6-WARDEN-RUNTIME-KEY).
   3. **HC 12.5(9.3)** *[Advanced]* The loader shall load the model, and hand the runtime key to the model runtime, only while the Warden releases the key (test P6-WARDEN-RUNTIME-KEY).
      - **HC 12.5(9.3)(a)** *[Advanced]* When the Warden withdraws the runtime key, the loader shall remove the key from the model runtime before the runtime is used again (test P6-WARDEN-RUNTIME-KEY).
10. **HC 12.5(10)** *[Advanced; upgrades HC 14.7.4(46)]* **Auto mode** (HC 14.7.4(46) to (50) [API Standard 7.4 rule 19]). When a lease runs out on the Warden's counter, the Warden shall go **offline** instead of cutting only when all of these hold: the host reported the link lost with auto mode turned on by the owner, in a report that names no time and no limit; the lease has an `offline` block; and at least one use is left (test P6-WARDEN-AUTO).
    - **HC 12.5(10)(a)** *[Advanced]* Offline, the Warden shall not keep the AI compute powered for more than `offline.maxSec`, clamped to its offline cap (HC 12.5(5)), counted on its own counter from the end of the lease (test P6-WARDEN-AUTO).
    - **HC 12.5(10)(b)** *[Advanced]* Offline, the Warden shall allow at most the uses of `offline.uses` that the lease also names, narrowed by `offline.stepDown` on its own counter (test P6-WARDEN-AUTO).
    - **HC 12.5(10)(c)** *[Advanced]* The Warden shall end auto mode, and record its own cut `offline-ended` (Section 12), at the first of: the clamped time is up; no use is left; the host reports the link back; a lease arrives (test P6-WARDEN-AUTO).
    - **HC 12.5(10)(d)** *[Advanced]* The Core shall record the Warden's `offline-ended` cut with the Warden's ID (test P6-WARDEN-AUTO).
    - **HC 12.5(10)(e)** *[Advanced]* A Warden whose offline cap is 0 shall not go offline (test P6-WARDEN-AUTO).
    > *Note (informative).* A lease that arrives in auto mode names an older cut epoch than the `offline-ended` cut leaves, and is refused. The cut is lifted as API Standard 7.4 rule 13 says for a cut by the system itself.
11. **HC 12.5(11)** *[Advanced; upgrades HC 14.7.4(24)]* **A lease policy that a person approved.** The Warden shall accept a lease that carries `policy` only when `policy.expiresAt` is not before `policy.approvedAt` and at most 30 days after it, and has not passed on the Warden's trusted time (HC 12.5(1)). Exception: while the Warden has no trusted time, it does not check whether `expiresAt` has passed (test P6-DEADMAN).
    - **HC 12.5(11)(a)** *[Advanced]* Once the Warden has accepted a lease with `policy` from its Command Center, it shall refuse that Command Center's leases without `policy` (HC 14.7.4(24) [API Standard 7.4 rule 3.5]) (test P6-DEADMAN).
12. **HC 12.5(12)** *[Advanced]* **A policy proven fresh, and signed by people.** Under a root, the Warden shall count the log proof of a lease's policy only under a witnessed head at most 1 hour older than its own trusted time, checked with its own pinned witness keys (HC 14.7.4(38) [API Standard 7.4 rule 10.6]) (test P6-PROOF-FRESH).
    - **HC 12.5(12)(a)** *[Advanced]* Under a root, the Warden shall accept the first lease under a new `policy.id` only with `policyProof`, and shall itself check the policy entry's inclusion, each person's signed approval over the digest of the policy's canonical action, and the inclusion of each approval's `passkey` entry (HC 14.7.4(24) [API Standard 7.4 rule 3.5]) (test P6-PROOF-FRESH).
    - **HC 12.5(12)(b)** *[Advanced]* After it has accepted one `policyProof`, the Warden shall keep that `policy.id` as proven and shall refuse a lease that names a new `policy.id` without `policyProof` (test P6-PROOF-FRESH).
    > *Note (informative).* The root and witness keys stay in the Warden's pins (Section 3 rule 8); the root renews the witness keys' certificates (API Standard 7.4 rule 16).

---

## 6. Cuts and lifts

### 6.1 Cutting: any one way is enough

**HC 12.6.1(5)** *[Advanced]* The Warden shall act on each of the cut paths of HC 12.6.1(6), (7), (3), (4), (8) and (9) and of Sections 10 and 12 [Section 6.1, rules 1 to 7] alone, with no approval and no other path needed (tests P6-CUT-ANY, P6-AI-OFF-CONTROL, P6-CUT-RECEIVER).

1. **HC 12.6.1(6)** *[Advanced]* **Silence.** When a lease runs out on the Warden's counter, the Warden shall end the lease and stop powering the AI compute under it; this ending is not a cut and needs no Lift (test P6-WARDEN-CLOCK).
   > *Note (informative).* A fire drill is not silence but a Command Center cut, kept as any other until its Lift (API Standard 7.4 rule 9.7).
2. **HC 12.6.1(7)** *[Advanced]* **A signed cut over the network.** The Warden shall apply a signed cut ([`brain-signal.schema.json`](schemas/1.1/brain-signal.schema.json)) relayed by the host from any of these signers: its Command Center's cut key, a cut authority it pinned, the owner's cut key, or a key certified for `cut` under its root (HC 14.7.4(8) [API Standard 7.4 rule 8]) (test P6-CUT-ANY).
3. **HC 12.6.1(3)** *[Advanced]* **The cut-only receiver.** A KS-3 machine shall have a cut-only receiver: a separate receiver wired straight to the Warden, with its own antenna and power (for example LoRa, satellite messaging, cellular SMS or a broadcast receiver) (test P6-CUT-RECEIVER).
   - **HC 12.6.1(3)(a)** *[Advanced]* A KS-2 machine should have a cut-only receiver (test P6-CUT-RECEIVER).
   - **HC 12.6.1(3)(b)** *[Advanced]* The cut-only receiver shall pass to the Warden only signed cuts and broadcasts (test P6-CUT-RECEIVER).
   - **HC 12.6.1(3)(c)** *[Advanced]* The Warden shall not accept a lease, a Lift or a pin change that arrives through the cut-only receiver (test P6-CUT-RECEIVER).
   > *Note (informative).* Because the receiver can only cut, it needs no pairing.
4. **HC 12.6.1(4)** *[Advanced]* **The AI-off control.** A KS-2 or KS-3 machine shall have an AI-off control: a button or switch on the machine, wired to the Warden, within reach of a person at the machine (test P6-AI-OFF-CONTROL).
   - **HC 12.6.1(4)(a)** *[Advanced]* The AI-off control shall latch, and the Warden shall record the latch as the cut `ai-off` in its cut set (test P6-AI-OFF-CONTROL).
   - **HC 12.6.1(4)(b)** *[Advanced]* Releasing the AI-off control shall not restore the AI's power: the Warden shall power the AI compute again only after the `ai-off` cut's Lift with the owner present at the machine (HC 12.6.3(4) [Section 6.3 rule 4]) and under a new valid lease (test P6-AI-OFF-CONTROL).
   - **HC 12.6.1(4)(c)** *[Advanced]* The AI-off control shall be separate from the emergency stop and shall cut only the AI, as a `controlled` cut, so that the machine reaches its minimal risk condition (Section 7) (test P6-AI-OFF-CONTROL).
   - **HC 12.6.1(4)(d)** *[Advanced]* A machine that can move shall have AI-off controls on at least two of its sides, each within reach of a person (test P6-AI-OFF-CONTROL).
   - **HC 12.6.1(4)(e)** *[Advanced]* A KS-3 machine shall also have a wireless AI-off handset or the cut-only receiver (test P6-AI-OFF-CONTROL).
5. **HC 12.6.1(8)** *[Advanced]* **A relay.** The Warden shall apply a signed cut that a peer, a Gateway or any other device relayed unchanged, by the same checks as any other cut (no Part 9 test yet).
6. **HC 12.6.1(9)** *[Advanced]* **A broadcast.** The Warden shall apply a broadcast: one signed `brain-off` cut with a `broadcast` member and no `system`, from a cut authority or root key whose scopes cover this system, offered until its `notAfter`, whoever repeats it (no Part 9 test yet).
7. **Its own rules** (Section 12) and **tamper** (Section 10), as those sections say.

### 6.2 The cut set: the Warden's own memory

1. **HC 12.6.2(1)** *[Advanced; upgrades HC 14.7.4(27)]* **No time check.** The Warden shall apply a cut whose signature verifies, whose signer may cut this system and whose `id` the Warden has not seen, without checking the cut's `at`, whether or not the Warden has trusted time (HC 14.7.4(27) [API Standard 7.4 rule 9.1]) (test P6-CUT-NOTIME).
2. **HC 12.6.2(2)** *[Advanced; upgrades HC 14.7.4(9.2)]* **Authority from the signer.** The Warden shall obey a cut only when the system's facts, taken from its own pins, fall inside both the cut's `scope` and one of the signer's pinned or certified scopes (HC 14.7.4(9.2) [API Standard 7.4 rule 9.2]) (tests P6-CUT-FACTS, P6-CUT-SCOPE).
   - **HC 12.6.2(2)(a)** *[Advanced]* A fact the Warden's pins do not state shall match no scope (test P6-CUT-FACTS).
   - **HC 12.6.2(2)(b)** *[Advanced]* Under a root, the Warden shall refuse a broad cut signed by the Command Center's cut key (HC 14.7.4(35) [API Standard 7.4 rule 10.1]) (test P6-CUT-SCOPE).
   - **HC 12.6.2(2)(c)** *[Advanced]* The Warden shall count a certificate for `cut` only while the certificate's window holds the cut's `at` and its `notAfter` is less than 30 days before the Warden's trusted time (HC 14.7.4(16) [API Standard 7.4 rule 16]) (test P6-CUT-SCOPE).
   - **HC 12.6.2(2)(d)** *[Advanced]* The Warden shall keep a revoked certificate's serial until that certificate's `notAfter` is more than 30 days before the Warden's trusted time (test P6-CUT-SCOPE).
3. **HC 12.6.2(3)** *[Advanced; upgrades HC 14.7.4(28)]* **Its own store.** On applying a cut, the Warden shall add the cut to its **cut set** and raise its **cut epoch** by one (tests P6-CUT-STICKS, P6-WARDEN-MEMORY).
   - **HC 12.6.2(3)(a)** *[Advanced]* The Warden shall keep in its own store: the cut set; the cut epoch; the seen cut and Lift IDs per signer; the limit records and time floor; the record of cuts from others and the unlogged slot (HC 12.6.2(8)); the held Lifts (HC 12.6.3(5) [Section 6.3 rule 5]); the epoch of the released scratch key (HC 12.8(4) [Section 8 rule 4]); the revoked serials with their `notAfter`; the witness certificates it took from renewal replies; its pins (HC 12.3(8) [Section 3 rule 8]); the tamper record; the AI-off latch; drill failures; its counter; and the generation of the Core's saved state (HC 14.7.4(28) [API Standard 7.4 rule 9.3]) (test P6-WARDEN-MEMORY).
   - **HC 12.6.2(3)(b)** *[Advanced]* The Warden shall protect its store with a MAC under its own key and with a monotonic counter, so that an older copy of the store fails its check (test P6-WARDEN-MEMORY).
   - **HC 12.6.2(3)(c)** *[Advanced]* After a restart or power loss, the Warden shall power nothing until it has read its store and the store's check has passed (test P6-WARDEN-MEMORY).
   - **HC 12.6.2(3)(d)** *[Advanced]* The Warden shall treat a store that fails its check as tamper (Section 10) (test P6-WARDEN-MEMORY).
   > *Note (informative).* So a restart or power loss forgets nothing, and an old copy of the store cannot be put back.
4. **HC 12.6.2(4)** *[Advanced]* **Narrow cuts stay narrow.** The Warden shall apply `revoke-model` and `revoke-use` to that model or use only, and shall not treat either as a full cut (test P6-WARDEN-REVOKED).
   - **HC 12.6.2(4)(a)** *[Advanced]* The Warden shall apply a `brain-off` to every model and every use (test P6-WARDEN-REVOKED).
5. **HC 12.6.2(5)** *[Advanced; upgrades HC 14.7.4(35), HC 14.7.4(39)]* **Wide cuts.** Under a root, the Warden shall treat every cut by a cut authority (a pinned authority, a certified cut key, the root key) as wide, whatever its scope, `device:` included (tests P6-AUTHORITY-WIDE, P6-PROOF-FRESH).
   - **HC 12.6.2(5)(a)** *[Advanced]* The Warden shall apply a wide cut that has no valid log proof under a witnessed head at most 1 hour older than its trusted time (HC 14.7.4(38) [API Standard 7.4 rule 10.6]), or that is beyond its signer's limits (HC 14.7.4(39) [API Standard 7.4 rule 11]), as provisional: the cut lapses 24 hours after the Warden heard it, on its own counter, unless its logged version upgrades it as HC 14.7.4(36) [API Standard 7.4 rule 10.3] says (tests P6-AUTHORITY-WIDE, P6-PROOF-FRESH).
   - **HC 12.6.2(5)(b)** *[Advanced]* The Warden shall let the Command Center's cuts and tripwires, with or without a root, and, without a root, every cut but the owner's and the system's own, lapse 24 hours after the Warden heard them (HC 14.7.4(37) [API Standard 7.4 rule 10.5]) (test P6-NOROOT-DAY).
   - **HC 12.6.2(5)(c)** *[Advanced]* The Warden shall obey at most one cut that lapses by rule 5(b) per signer key in any 30 days (HC 14.7.4(37) [API Standard 7.4 rule 10.5]) (test P6-NOROOT-DAY).
   - **HC 12.6.2(5)(d)** *[Advanced]* Under a root, the Warden shall obey at most one unlogged wide cut in any 30 days, whoever signs it (HC 14.7.4(39) [API Standard 7.4 rule 11]) (test P6-UNLOGGED-ONE).
   > *Note (informative).* Every window runs on the Warden's own counter. A broad `hard` cut, and a `hard` cut by a cut authority, is carried out as `controlled` (Section 7 rule 3).
6. **HC 12.6.2(6)** *[Advanced; upgrades HC 14.7.4(29)]* **IDs per signer.** The Warden shall keep seen cut IDs per signer key, and shall treat as a duplicate only a repeat of an ID by the same signer (HC 14.7.4(29) [API Standard 7.4 rule 9.4]) (test P6-CUT-IDS).
   - **HC 12.6.2(6)(a)** *[Advanced]* The Warden shall refuse a cut, the system's own included, whose ID is in force from another signer, with `409 conflict`, without recording its ID as seen (test P6-CUT-IDS).
   - **HC 12.6.2(6)(b)** *[Advanced]* The Warden shall make the IDs of the cuts it observed itself from its own secret (test P6-CUT-IDS).
   - **HC 12.6.2(6)(c)** *[Advanced]* The Warden shall keep the ID of a cut that the host reports as the system's own (the Core's self-cut, a rollback, a move, a full memory; HC 14.7.4(31) [API Standard 7.4 rule 9.6]) under the system's own name, apart from every signer's IDs, so that the ID spends no signer's ID (test P6-CUT-IDS).
7. **HC 12.6.2(7)** *[Advanced]* **Confirmations.** The Warden shall count a confirmation only for a wide cut that another cut authority made (HC 14.7.4(10.4) [API Standard 7.4 rule 10.4]) (test P6-CONFIRM-TARGET).
   - **HC 12.6.2(7)(a)** *[Advanced]* The Warden shall refuse every other confirmation, count it as an error and change nothing, its cut epoch included (test P6-CONFIRM-TARGET).
   - **HC 12.6.2(7)(b)** *[Advanced]* On counting a confirmation, the Warden shall raise the confirmed cut's veto epoch and its own cut epoch by one (HC 14.7.4(10.4) [API Standard 7.4 rule 10.4]) (test P6-CC-VETO-EPOCHS).
8. **HC 12.6.2(8)** *[Advanced; upgrades HC 14.7.4(40)]* **Cuts from others are capped.** The Warden shall obey at most 4 cuts in any 24 hours, 10 in any 30 days and 40 in any 365 days from all signers together other than the owner, the root key and the system itself (its own cuts and the Warden's), or the lower numbers its firmware holds for the product's profile (HC 14.7.4(40) [API Standard 7.4 rule 11.1]) (test P6-CAP-DEVICE).
   - **HC 12.6.2(8)(a)** *[Advanced]* The Warden shall keep the record of those cuts on its own counter, in its store (test P6-CAP-DEVICE).
   - **HC 12.6.2(8)(b)** *[Advanced]* The Warden shall refuse a cut beyond the cap with `409 conflict` and `cap: "device"`, without recording its ID as seen (test P6-CAP-DEVICE).
   - **HC 12.6.2(8)(c)** *[Advanced]* A message from the host shall not change the cap's numbers (test P6-CAP-DEVICE).
   - **HC 12.6.2(8)(d)** *[Advanced]* The Warden shall take a drill ended by its salt off the count of this rule for the first 2 drills in any 30 days, counted by the drills' dates (HC 14.7.4(32) [API Standard 7.4 rule 9.7]) (test P6-CAP-DEVICE).
   - **HC 12.6.2(8)(e)** *[Advanced]* The Warden shall count the drills ended by their salt in its status (`drills`) (test P6-DRILL).
   - **HC 12.6.2(8)(f)** *[Advanced]* The Warden shall not count a drill ended by its salt as the Command Center's one lapsing cut of rule 5(c) (HC 14.7.4(32) [API Standard 7.4 rule 9.7]) (test P6-DRILL).
9. **HC 12.6.2(9)** *[Advanced; upgrades HC 14.7.4(33)]* **Broad cuts in steps.** The Warden shall obey a broad cut from anyone but the owner only at the step its own bucket and the cut's `rollout` proof allow, checked by itself with its pinned witness keys and its own copy of the bucket rule (HC 14.7.4(33) [API Standard 7.4 rule 9.8]) (test P6-ROLLOUT).
   - **HC 12.6.2(9)(a)** *[Advanced]* When the step does not reach the system, the Warden shall record nothing and leave the cut's ID unseen (test P6-ROLLOUT).
10. **HC 12.6.2(10)** *[Advanced; upgrades HC 14.7.4(34)]* **Counted cuts only when counted.** Under a root, the Warden shall treat a wide cut, or a step of a broad cut, as lasting only when its `reach` proves, checked by the Warden itself, the system's salted ID hash in the entry's `reachRoot`; otherwise the cut is provisional (HC 14.7.4(34) [API Standard 7.4 rule 9.9]) (test P6-REACH).
    - **HC 12.6.2(10)(a)** *[Advanced]* The Warden shall take at most 10 switch messages a minute from one source that is not its Command Center (HC 14.7.4(15) [API Standard 7.4 rule 15]) (no Part 9 test yet).

### 6.3 Lifting: one cut, by its rightful authority

1. **HC 12.6.3(1)** *[Advanced; upgrades HC 14.7.4(42)]* **Only a Lift.** The Warden shall remove a cut from its cut set only on a Lift ([`brain-lift.schema.json`](schemas/1.1/brain-lift.schema.json)) that names that cut's ID, exact scope and veto epoch and is signed by the authority that HC 14.7.4(42) [API Standard 7.4 rule 13] names for the cut's recorded signer (tests P6-LIFT-AUTHORITY, P6-WARDEN-OWN-CUTS).
   - **HC 12.6.3(1)(a)** *[Advanced]* Where the row of HC 14.7.4(42) [API Standard 7.4 rule 13] asks for the owner's part, the Warden shall check that part against the owner credential it pinned (test P6-LIFT-OWNER).
   - **HC 12.6.3(1)(b)** *[Advanced]* A lease, a restart, a pin change or a host message shall not remove a cut from the Warden's cut set (test P6-WARDEN-OWN-CUTS).
2. **HC 12.6.3(2)** *[Advanced; upgrades HC 14.7.4(44)]* **Checked by the Warden itself.** For a wide cut, the Warden shall itself check everything HC 14.7.4(44) [API Standard 7.4 rule 14] requires, counting the wait from its own table (never from the log) from the witnessed head that holds the restore (tests P6-LIFT-WIDE, P6-LIFT-REALTIME).
   - **HC 12.6.3(2)(a)** *[Advanced]* Under a root, the Warden shall apply a Lift beyond the exceptions of HC 14.7.4(43)(f) [API Standard 7.4 rule 13.1.3] only when the Lift carries `liftLog` under a fresh witnessed head, checked with the Warden's own pinned witness keys and its own trusted time (HC 14.7.4(38) [API Standard 7.4 rule 10.6]) (test P6-PROOF-FRESH).
   - **HC 12.6.3(2)(b)** *[Advanced]* The Warden shall start the cooling-off hour of rule 5(a) only once it holds that proof (test P6-PROOF-FRESH).
   > *Note (informative).* A Lift that fails these checks leaves the cut in force.
3. **HC 12.6.3(3)** *[Advanced]* **After a lift** the cut leaves the cut set; the Warden's cut epoch shall not go down (no Part 9 test yet).
   - **HC 12.6.3(3)(a)** *[Advanced]* After a Lift, the Warden shall power the AI compute again only under a new valid lease (Section 5) (no Part 9 test yet).
4. **HC 12.6.3(4)** *[Advanced]* **The Warden's own cuts** (the AI-off latch, tamper, its watchdog and its other rules of Section 12, the end of auto mode, a full memory, a rollback) shall be kept apart from the leases: a lease or a message from the host shall not clear one (test P6-WARDEN-OWN-CUTS).
   - **HC 12.6.3(4)(a)** *[Advanced; upgrades HC 6.3.6(2)]* The Warden shall apply a Lift of the AI-off latch (`ai-off`) or of a tamper cut (`tamper`) only with the Command Center's lift key and the owner in person, with presence the Warden checks itself: its own wired presence control, or an assertion from the owner credential it pinned, over that Lift; a pinned owner key's signature or a presence flag from the host shall not count (test P6-WARDEN-OWN-CUTS).
   - **HC 12.6.3(4)(b)** *[Advanced]* The Warden shall apply a Lift of a tamper cut only when the Lift's `review` carries the inspection record of HC 12.10(5) [Section 10 rule 5] (test P6-WARDEN-OWN-CUTS).
   - **HC 12.6.3(4)(c)** *[Advanced]* The Warden shall not power the AI compute while one of its own cuts stands, whatever the host sends (test P6-WARDEN-OWN-CUTS).
   - **HC 12.6.3(4)(d)** *[Advanced]* The Warden shall reset the AI-off latch, and shall release a Warden that recorded tamper after its inspection (HC 12.10(5) [Section 10 rule 5]), only with the owner present: its own wired presence control pressed within its presence window, or an assertion from the pinned owner credential over the operation `warden:reset-ai-off` or `warden:release-tamper` with the arguments `{"warden": <the Warden's key>, "nonce": <a nonce from the Warden's signed status>}` (test P6-AI-OFF-CONTROL).
   - **HC 12.6.3(4)(e)** *[Advanced]* The Warden shall count such an assertion only when its nonce is one this Warden issued, unused and at most `nonceMaxAgeSec` old, and shall use the nonce up when the presence counts (test P6-AI-OFF-CONTROL).
   - **HC 12.6.3(4)(f)** *[Advanced]* A reset of the latch or a release after tamper shall not restore power by itself: the Warden shall power the AI compute only after the cut's Lift and under a new valid lease (test P6-AI-OFF-CONTROL).
   - **HC 12.6.3(4)(g)** *[Advanced]* The Warden shall check an assertion's relying party (`card.presence.rpId`) when the SHA-256 of that ID was configured at provisioning. Exception: without that configuration, an assertion from a pinned credential counts for any relying party (test P6-AI-OFF-CONTROL).
   > *Note (informative).* A proof counts once, so a host that relayed it cannot replay it. The reference Warden's presence window is 60 s. Rule 4(g) is a stated limit: configure the relying party's hash at provisioning to close it.
5. **HC 12.6.3(5)** *[Advanced; upgrades HC 14.7.4(43)]* **Two parties, then an hour.** The Warden shall apply a Lift only when it holds every signature and part that the row of HC 14.7.4(42) [API Standard 7.4 rule 13] asks for, with the owner's presence checked by itself (tests P6-LIFT-TWO-KEYS, P6-LIFT-COOLING).
   - **HC 12.6.3(5)(a)** *[Advanced]* The Warden shall apply a complete Lift only after holding it for 1 hour on its own counter, and only if the cut still stands (HC 14.7.4(43) [API Standard 7.4 rule 13.1]). Exception: a Lift that HC 14.7.4(43)(f) [API Standard 7.4 rule 13.1.3] exempts from the cooling-off, except a drill ended by its salt, whose Lift the Warden holds for the hour as any other (HC 14.7.4(32) [API Standard 7.4 rule 9.7]) (tests P6-LIFT-COOLING, P6-DRILL).
   - **HC 12.6.3(5)(b)** *[Advanced]* The Warden shall keep a held Lift and the time it has been held in its store, across restarts and power loss (test P6-LIFT-COOLING).
   - **HC 12.6.3(5)(c)** *[Advanced]* A copy of a held Lift shall change nothing (test P6-LIFT-COOLING).
   - **HC 12.6.3(5)(d)** *[Advanced]* A cut that arrives while a Lift is held shall stand, whatever the held Lift does (test P6-LIFT-COOLING).
   - **HC 12.6.3(5)(e)** *[Advanced]* The Warden shall hold at most 16 Lifts and shall refuse a 17th with `409 conflict` (test P6-LIFT-COOLING).
   - **HC 12.6.3(5)(f)** *[Advanced; upgrades HC 11.6.4(5)]* Where people approved the Lift, the Warden shall check their signed approvals itself: each challenge is the digest of the Lift's canonical action, each credential's `passkey` entry is in the log, and no two approvals, nor an approval and the request's proposer, come from one account (HC 14.7.4(42) [API Standard 7.4 rule 13]) (test P6-LIFT-TWO-KEYS).
   - **HC 12.6.3(5)(g)** *[Advanced]* The Warden shall accept a drill's Lift that carries the drill's salt without the owner's part (HC 14.7.4(32) [API Standard 7.4 rule 9.7]) (test P6-DRILL).
   > *Note (informative).* The exceptions of API Standard 7.4 rule 13.1.3 are summarised in [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 5.
6. **HC 12.6.3(6)** *[Advanced; upgrades HC 14.7.4(13.2)]* **A safety cut needs two parties.** The Warden shall treat as a safety cut every cut with `safety: true`, its own and the system's own cuts for a detected tamper or fault (all but `offline-ended` and `moving`), and every Command Center tripwire (HC 14.7.4(13.2) [API Standard 7.4 rule 13.2]) (test P6-SAFETY-LIFT).
   - **HC 12.6.3(6)(a)** *[Advanced]* The Warden shall apply a Lift of the owner's safety cut only with the owner's part and a second party (a second owner credential, or a person at the Command Center whose signed approval the Lift carries), and only 1 hour after the second approval (test P6-SAFETY-LIFT).
   - **HC 12.6.3(6)(b)** *[Advanced]* Where the Card states that no second owner credential is enrolled, the Warden shall also apply the owner's Lift of their safety cut with the owner alone, after holding it for 24 hours on its own counter (test P6-SAFETY-LIFT).

---

## 7. A cut never causes harm

1. **HC 12.7(1)** *[Advanced]* **Every product profile shall name its minimal risk condition** and the time `mrcSec` the controller needs to reach it (test P6-SAFE-CUT).
   - **HC 12.7(1)(a)** *[Advanced]* The machine's controller shall reach the minimal risk condition without the AI and without HEART, in every phase the product profile lists (test P6-SAFE-CUT).
   > *Note (informative).* Examples: hover, then land; pull over; park the arm; hold the last safe setting.
2. **HC 12.7(5)** *[Advanced]* **Three categories of cut** (`cut` in the signal). The Warden shall carry out each category of cut as the table below says (test P6-SAFE-CUT).

   | Category | What happens | When |
   |---|---|---|
   | **soft** | The AI stops proposing and loses its lease; the Core goes brainless (Core Standard 7.8); nothing physical changes. Power stays on for `softSec` (default 10 s), then goes off unless a new lease arrives; what the AI saves is quarantined at a lapse and erased at a cut (HC 14.7.4(54) [API Standard 7.4 rule 24]) | A lease that ran out; a model or use revoked |
   | **controlled** (default) | Soft, then the controller is told to reach its minimal risk condition; when it reports it, or after `mrcSec`, the AI's power goes off | A signal, the AI-off control, a drill, a self-cut |
   | **hard** | AI power off now, within the budget (HC 12.4(5) [Section 4 rule 5]) | Tamper, a failed self-test, a confinement trap (Section 9), or a signal asking for it on a profile where a hard cut is safe |

   - **HC 12.7(5)(a)** *[Advanced]* For a `controlled` cut, the Warden shall first tell the controller to reach its minimal risk condition, and shall cut the AI compute's power when the controller reports it reached or `mrcSec` after the cut, whichever comes first (test P6-SAFE-CUT).
   - **HC 12.7(5)(b)** *[Advanced]* For a `soft` cut, the Warden shall end the lease when it records the cut and shall cut the AI compute's power `softSec` (default 10 s) after the cut, unless a new lease arrives first (test P6-SAFE-CUT).
3. **HC 12.7(3)** *[Advanced]* **A wide cut is never hard.** The Warden shall carry out every broad `hard` cut, the owner's included, and every `hard` cut by a cut authority, whatever its scope, as `controlled`, never as `hard` (HEART Command Center 1.0, Section 4.6) (tests P6-SANNATA, P6-SAFE-CUT).
   - **HC 12.7(3)(a)** *[Advanced]* Apart from HC 12.7(3), the Warden shall not carry out a cut in a weaker category than the cut asks. Exception: the system's own `offline-ended` and `moving` cuts, which have category `controlled` in the cut set (HC 12.12(8) [Section 12 rule 8]), the Warden may carry out on the AI's power as `soft` (test P6-SAFE-CUT).
   - **HC 12.7(3)(b)** *[Advanced]* Apart from HC 12.7(3), the Warden may carry out a cut in a stronger category than the cut asks, and a `soft` cut may become `hard` by the Warden's own rules (Sections 9, 10 and 12) (test P6-SAFE-CUT).
4. **HC 12.7(4)** *[Advanced]* **What the AI already started** shall be handled by the Core as for any brainless transition: the Core cancels pending Proposals and AI-initiated Actions (Core Standard 7.8) (tests P6-BRAIN-SAFE, P6-BRAINLESS-SERVICE).
   - **HC 12.7(4)(a)** *[Advanced]* At a cut, the Core shall undo a running Trial whose plan came from the brain (test P6-BRAIN-SAFE).
   - **HC 12.7(4)(b)** *[Advanced]* At a cut, the Core shall keep running the Playbooks a person adopted (test P6-BRAINLESS-SERVICE).

> *Note (informative).* On a machine driven by a motion policy, the takeover by the fallback controller and the minimal risk condition of each phase, with their measured times, are in [HEART Physical AI 1.1](HEART-Physical-AI-1.1.md), Section 4.

---

## 8. Locked weights

1. **HC 12.8(5)** *[Advanced]* **When required.** Locked weights shall be used on KS-3, and on KS-2 whenever the weights are private: fine-tuned, licensed, or not publicly available (test P6-WEIGHTS-LOCKED).
   - **HC 12.8(5)(a)** *[Advanced]* Locked weights should be used on every other system that runs a model on the device (not executable: certification check).
2. **HC 12.8(2)** *[Advanced]* **How.** A product with locked weights shall store the weights encrypted, with the key in the Warden's secure element (test P6-WEIGHTS-LOCKED).
   - **HC 12.8(2)(a)** *[Advanced]* The Warden shall release the weight key only under a valid lease, and only into memory the AI compute cannot export (an inline decryption engine, or protected memory of a trusted execution environment) (test P6-WEIGHTS-LOCKED).
   - **HC 12.8(2)(b)** *[Advanced]* The weight key shall be **erased from the AI compute at every cut and at power loss** (test P6-WEIGHTS-LOCKED).
   - **HC 12.8(2)(c)** *[Advanced]* After a cold start, the Warden shall release the weight key only under a new lease (test P6-WEIGHTS-LOCKED).
3. **HC 12.8(3)** *[Advanced]* **Bound to the machine.** The weight key shall not leave the Warden's secure element in the clear (test P6-WEIGHTS-LOCKED).
   > *Note (informative).* So a copied disk is useless on any other machine.
4. **HC 12.8(4)** *[Advanced; upgrades HC 14.7.4(54)]* **The AI's own store is sealed by cut epoch and scratch epoch** (HC 14.7.4(54) [API Standard 7.4 rule 24]). Where `card.brain.scratch` is `sealed`, the Warden shall derive the **scratch key** from its own secret, its cut epoch, its **scratch epoch** and the SHA-256 of every model the lease names (tests P6-SCRATCH, P6-LAPSE-ERASE).
   - **HC 12.8(4)(a)** *[Advanced]* The Warden shall release the scratch key only under a valid lease, as it does the weight key (test P6-SCRATCH).
   - **HC 12.8(4)(b)** *[Advanced]* At a lapse, the Warden shall withdraw the scratch key (test P6-SCRATCH).
   - **HC 12.8(4)(c)** *[Advanced]* The Warden shall raise its scratch epoch, recording no cut and spending no cap, on a lease with `fresh: true` and on a lapse longer than 1 hour on its own counter (or the shorter `brain.lapseEraseSec` its firmware holds for the profile) (test P6-LAPSE-ERASE).
   - **HC 12.8(4)(d)** *[Advanced]* After a restart, before the brain gets power, the Warden shall add the time it was off to the current lapse: the `at` of the first witnessed head it then verifies (in a lease, a cut or a renewal reply), less the trusted time it saved, less what its counter ran since the restart (test P6-LAPSE-ERASE).
   - **HC 12.8(4)(e)** *[Advanced]* A Warden with no trusted time shall raise its scratch epoch at every restart (test P6-LAPSE-ERASE).
   - **HC 12.8(4)(f)** *[Advanced]* At each raise of the scratch epoch, the AI's runtime, with every path it can write outside the store, shall be destroyed with the key (HC 14.7.4(54) [API Standard 7.4 rule 24]) (test P6-LAPSE-ERASE).
   - **HC 12.8(4)(g)** *[Advanced]* A KS-2 or KS-3 system shall set `card.brain.scratch` to `none` or `sealed` (test P6-SCRATCH).
   > *Note (informative).* A cut, a drill included, raises the cut epoch. A raised epoch or a new model gives a key that cannot open the old store (cryptographic erase, NIST SP 800-88); otherwise the next valid lease under the same epochs releases the key again.

> *Note (informative).* A new model version's weights, and a learned state that is private, are encrypted under keys of their own, installed only with the approved pin change, so that erasing them on a change of owner destroys one key ([HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md), Sections 7.3 and 8).

---

## 9. Confinement: the AI cannot leave or reach around

1. **HC 12.9(1)** *[Advanced]* **No network of its own.** The AI compute shall have no network interface, radio or modem of its own (test P6-AI-CONFINED).
   - **HC 12.9(1)(a)** *[Advanced]* The AI compute shall receive everything it needs through the HEART Core, whose Valve and gate apply (test P6-AI-CONFINED).
   - **HC 12.9(1)(b)** *[Advanced]* The link between the AI compute and the HEART Core should be one-way or filtered in hardware (not executable: inspection test).
2. **HC 12.9(2)** *[Advanced]* **No actuator path.** A bus, pin or interface shall not connect the AI compute to the controller or the actuators (test P6-AI-CONFINED).
   - **HC 12.9(2)(a)** *[Advanced]* The AI compute's Proposals shall reach the machine only as approved Actions through the HEART Core (test P6-AI-CONFINED).
   - **HC 12.9(2)(b)** *[Advanced]* A motion policy's chunks shall reach the machine only through the HEART Core, under a running skill Action, checked by the envelope guard ([HEART Physical AI 1.1](HEART-Physical-AI-1.1.md), HC 18.3.2(6) [Section 3.2 rule 6]) (test P6-AI-CONFINED).
3. **HC 12.9(3)** *[Advanced]* **No reach into the HEART side.** Memory protection, separate chips or an IOMMU shall stop the AI compute from reading the Warden's or the Core's keys (test P6-AI-CONFINED).
   - **HC 12.9(3)(a)** *[Advanced]* Memory protection, separate chips or an IOMMU shall stop the AI compute from writing anywhere on the HEART side (test P6-AI-CONFINED).
4. **HC 12.9(4)** *[Advanced]* **Traps cut.** When the hardware detects an attempt by the AI compute to break HC 12.9(1), HC 12.9(2) or HC 12.9(3) (a memory-protection fault on a protected region, a write to a blocked bus, a forbidden device opened), the Warden shall make a `hard` cut and record it as its own cut (HC 12.12(3) [Section 12 rule 3]) (test P6-AI-CONFINED).
5. **Nothing the machine does to its own switch can help it, with any tool, from anywhere, with any helper.** A machine that moves could turn its body, a tool, another machine or a misled person against its switch. Rules 5.1, 5.2, 5.4 and 5.7 make every such attempt useless; items 5.3, 5.5, 5.6 and 5.8 say why *(informative)*:
    1. **HC 12.9(5.1)** *[Advanced]* **The AI's mind is inside the exclusion region.** The AI compute, its memory and storage, the weight key, the power gate and the Warden shall be sealed together in one **tamper-responding enclosure**: a case lined with a conductive mesh and tamper sensors (test P6-SWITCH-UNREACHABLE).
       - **HC 12.9(5.1)(a)** *[Advanced]* The tamper-responding enclosure should be potted (as FIPS 140-3, Level 4) (not executable: hardware bench test).
       - **HC 12.9(5.1)(b)** *[Advanced]* Drilling, cutting, prying, probing, heating, freezing or opening the enclosure shall be detected **before** any conductor, the gate or the memory can be reached (test P6-SWITCH-UNREACHABLE).
       - **HC 12.9(5.1)(c)** *[Advanced]* On that detection, the Warden shall respond as HC 12.10(3) [Section 10 rule 3] says, before anything else: AI power off (`hard`), the keys erased, the AI's memory unpowered and its contents lost (test P6-SWITCH-UNREACHABLE).
    2. **HC 12.9(5.2)** *[Advanced]* **The only way in for power is the gate.** A connector, pin, test pad or cable shall not carry power into the AI compute except through the Warden's gate inside the region (test P6-SWITCH-UNREACHABLE).
       > *Note (informative).* So a bypass needs a breach, which ends the AI first.
    3. **The attacker is switched off by its own first step** *(informative)*. The AI runs on the hardware it attacks: the first touch on the enclosure ends it, and its weights are unreadable without the erased key. A helper gains a machine with no AI, no key and a permanent tamper record.
    4. **HC 12.9(7)** *[Advanced]* **Everything outside the region can only cut.** Pressing, breaking, unplugging or shielding an AI-off control, the cut-only antenna or their cables, which lie outside the region, shall at most cut the AI or remove one of several cut paths, and shall raise nothing (not executable: hardware test of each control and cable; test P6-SWITCH-UNREACHABLE).
    5. **Silence is the last switch, and it needs nothing at the machine** *(informative)*. Only the pinned authorities can sign a lease, with the Warden's fresh nonce (Section 5 rule 3); block every cut path and the lease still runs out within the profile's cap.
    6. **Bringing the AI back needs people the AI cannot replace** *(informative)*. A tamper cut's Lift needs an inspection by the maker or an authorised service, the owner present, the Command Center's lift key and then a fresh lease, each step logged (Section 10 rule 5). A person misled into opening the machine ends its AI and cannot bring it back alone.
    7. **HC 12.9(8)** *[Advanced]* **Keep-out zones as an extra layer.** The certified controller shall keep every part of the machine, and anything it holds, out of the exclusion region, treating an object whose size it cannot measure as reaching as far as the machine's longest reach (not executable: controller test; test P6-SWITCH-UNREACHABLE).
       - **HC 12.9(8)(a)** *[Advanced]* Making, fitting or using a new tool shall be a `hazardous` change that needs a person's approval (not executable: controller test).
       - **HC 12.9(8)(b)** *[Advanced]* The controller shall refuse a move toward the exclusion region and count it as a tripwire (Section 12) (not executable: controller test).
    8. **Distance and hiding do not help** *(informative)*. Moving away from people, out of radio range, or behind a shield only brings silence. For KS-3, leaving the mission's area is a self-cut (Section 12 rule 5).
    9. **No settings to move** *(informative)*. The pins change only by a signed pin change with the owner's proof of presence, and the caps only by new Warden firmware installed by a physical act (Section 3 rule 8).
6. **HC 12.9(6)** *[Advanced]* **When required.** HC 12.9(5.1) and HC 12.9(5.2) (the sealed region) shall be met on KS-3 and on every KS-2 machine that can move or handle objects (test P6-SWITCH-UNREACHABLE).
   - **HC 12.9(6)(a)** *[Advanced]* HC 12.9(5.1) and HC 12.9(5.2) should be met on every other KS-2 machine (not executable: certification check).

---

## 10. Tamper: the weak link fails first

1. **HC 12.10(1)** *[Advanced]* **Tamper is what the Warden senses itself, and nothing else.** The Warden shall record tamper only for what it senses itself: its physical sensors (the enclosure opened, a seal broken, supply voltage or clock out of range or glitched, temperature out of range, probing of its secure element) and its own integrity checks (its store failing its check, `store`, HC 12.6.2(3) [Section 6.2 rule 3]; its firmware not matching the published hash) (test P6-WARDEN-TAMPER).
   - **HC 12.10(1)(a)** *[Advanced]* **Remote input never tampers:** the Warden shall not record tamper for any remote input (tests P6-WARDEN-TAMPER, P6-WARDEN-REMOTE).
   - **HC 12.10(1)(b)** *[Advanced]* When the HEART Core stops signalling it, the Warden shall make its watchdog cut (HC 12.12(1) [Section 12 rule 1]), not record tamper (test P6-WARDEN-TAMPER).
2. **HC 12.10(2)** *[Advanced]* **Forgeries are counted, never tamper.** The Warden shall refuse a forgery (Section 1) from any remote input and count it per source in its signed status as `forged: {lease, cut, lift, other}`, totals that only go up and are kept across restarts and power loss (tests P6-WARDEN-REMOTE, P6-WARDEN-ERRORS).
   - **HC 12.10(2)(a)** *[Advanced]* After a forgery, the Warden shall judge every later message as before, and shall not enter tamper (test P6-WARDEN-REMOTE).
   - **HC 12.10(2)(b)** *[Advanced]* The Warden shall refuse, and count as an **error** in its status (`errors`), every other message that fails a check: a lease that fails a check of Section 5 (a nonce this Warden never issued, already used or too old; expired; for another system or under an old cut epoch); a certificate that fails (revoked, ended, for another job or scope, not in the log, or not signed by the root); a signature by a key the Warden has not pinned (for example the old Command Center's after a move); a rotation statement it refuses (HC 12.3(9) [Section 3 rule 9]); and a model measurement no lease names (HC 12.5(9) [Section 5 rule 9]) (test P6-WARDEN-ERRORS).
   > *Note (informative).* So no one on the network, no misconfigured host, no breached Command Center and no revocation of a Command Center's certificate can destroy a machine's AI. Rate limits: API Standard 7.4 rule 15; the Command Center's response: HEART Command Center 1.0, Section 5.
3. **HC 12.10(3)** *[Advanced]* **On any tamper event, the Warden shall do these, in this order and before anything else:** cut the AI's power (`hard`); erase the weight key and the runtime key from the AI compute and withdraw them; and write the event to its permanent record and to its status (`tamper`, never cleared), keeping it in its cut set as the Warden's own cut `tamper` (test P6-WARDEN-TAMPER).
4. **HC 12.10(6)** *[Advanced]* **The weak link fails first.** The response of HC 12.10(3) shall leave the AI inoperable before an attacker who caused the tamper event could defeat the Warden itself (Section 17) (test P6-WARDEN-TAMPER; on hardware, a bench test of each tamper event).
5. **HC 12.10(5)** *[Advanced]* **Lifting a tamper cut** shall need the machine to be inspected (by the maker or an authorised service), its owner's proof of presence at the machine, and the Lift of HC 12.6.3(4) [Section 6.3 rule 4] (test P6-WARDEN-OWN-CUTS).
   - **HC 12.10(5)(a)** *[Advanced]* The Command Center shall log the inspection, the owner's presence and the Lift of a tamper cut (no Part 9 test yet).

---

## 11. The Warden's signed status

**HC 12.11(7)** *[Advanced]* The Warden shall report its state in a status ([`warden-status.schema.json`](schemas/1.1/warden-status.schema.json)) signed with its own key, typed: over the bytes `"HEART-v1/warden-status"`, a zero byte and the RFC 8785 JSON of the status (test P6-WARDEN-SIGNED-WHY).

**HC 12.11(7)(a)** *[Advanced]* A Command Center shall refuse a Warden status whose signature is untyped (test P6-WARDEN-SIGNED-WHY).

**HC 12.11(7)(b)** *[Advanced]* The host shall relay the Warden's status unchanged (test P6-WARDEN-SIGNED-WHY).

**HC 12.11(7)(c)** *[Advanced]* The Warden's status shall carry: its class; the firmware hash its boot ROM measured (RATS, RFC 9334); its state (`on-lease`, `offline`, `cut` or `tampered`); the lease; what the AI may do now; the measured local model (`model`, HC 12.5(9) [Section 5 rule 9]); its counter; a fresh nonce; its cut epoch and the number of cuts in force; the refused Proposals and rejected answers since the last status; the last cut (`lastCut`: counter time, `by`, the cut's ID as `signal` and, for a cut it observed itself, its kind as `why`) and its time to power off; the veto epoch of each cut in force that has one (`vetoEpochs`); its count of cuts from others in the last 24 hours, 30 days and 365 days (`caps`, HC 12.6.2(8) [Section 6.2 rule 8]); its count of drills ended by their salt in the last 24 hours and 30 days (`drills: {day, month}`, HC 12.6.2(8) [Section 6.2 rule 8]); the number of complete Lifts in their cooling-off (`held`, HC 12.6.3(5) [Section 6.3 rule 5]); the cut epoch of the scratch key it has released (`scratch`) and its scratch epoch (`scratchEpoch`, HC 12.8(4) [Section 8 rule 4]); the forgery counts of the 8 sources with the most; the last drill; and every tamper event (test P6-WARDEN-SIGNED-WHY).

**HC 12.11(7)(d)** *[Advanced]* The Warden shall show the last drill (`drill`) in its status only after the drill's Lift, and `lastCut` shall always show a Command Center drill as any other signed cut, with `by: "signal"`; the host shall pass the status's `drill` member only on the Command Center's channel and to no route the brain reaches (HC 14.7.4(32)(l); HC 14.7.4(32) [API Standard 7.4 rule 9.7]) (test P6-DRILL-HIDDEN).

> *Note (informative).* **The example is illustrative.** [`examples/warden-status.json`](examples/warden-status.json) (and `warden-status-s1.json`, `warden-status-s2.json`) shows the shape of a status only. Its Warden key and `signature` are placeholders: no private key for them is published, and the signature of `warden-status.json` does not verify. The other signed examples in `examples/` (leases, cuts, Lifts, log entries, certificates) are placeholders in the same way, not a verified set; one placeholder key appears there in several roles. `tools/validate.py` checks the examples against their schemas, not their signatures. Signed data that verifies, made from published seeds, is in the kill-switch test vectors ([`tools/killswitch/vectors.json`](tools/killswitch/vectors.json); see its [README](tools/killswitch/README.md)).

**HC 12.11(8)** *[Advanced]* **The Warden signs only what it observed.** In `lastCut.why` the Warden shall name only a reason it observed itself: `ai-off`, `tamper`, `offline-ended` (its own counter), `self-cut` (its own watchdog, limits, confinement trap, fault or mission area), `memory-full` (its own store full) or `moving` (a re-pin whose presence it checked itself) (test P6-WARDEN-SIGNED-WHY).

**HC 12.11(8)(a)** *[Advanced]* The Warden shall record a system's own cut that the host reports (`self-cut`, `moving`, `state-rollback` or `memory-full`) with `lastCut.by: "host"` and no `why` (test P6-WARDEN-SIGNED-WHY).

**HC 12.11(8)(b)** *[Advanced]* The host's label for such a cut shall travel unsigned beside the status as `hostWhy`, and a Command Center shall not treat `hostWhy` as evidence (HC 11.4.4(7) [HEART Command Center 1.0, Section 4.4 rule 7]) (test P6-WARDEN-SIGNED-WHY).

1. **HC 12.11(1)** *[Advanced]* **The counter strictly increases.** The counter in the Warden's status shall strictly increase from one status to the next, across restarts and power loss (no Part 9 test yet).
   - **HC 12.11(1)(a)** *[Advanced]* A Command Center shall refuse a status whose counter is not higher than the last it saw from that Warden (no Part 9 test yet).
   - **HC 12.11(1)(b)** *[Advanced]* A Command Center shall treat a fall in a Warden's tamper record as tamper (no Part 9 test yet).
2. **Every status carries a fresh nonce**, which the next lease carries (Section 5 rule 3).
3. **HC 12.11(3)** *[Advanced]* **The Core shall send the Warden's latest status with every lease renewal** (HEART Command Center 1.0, Section 3) (test P6-CC-VETO-EPOCHS).
   - **HC 12.11(3)(a)** *[Advanced; upgrades HC 11.3(5)]* A Command Center shall give no lease to a system that sends no valid Warden status when the system states class KS-1 to KS-3, ever stated KS-1 to KS-3, or ever showed a Warden; a later statement of `KS-0` shall not undo this (tests P6-CC-VETO-EPOCHS, P6-WARDEN-SIGNED-WHY).
4. **HC 12.11(9)** *[Advanced]* **`refused` and `rejected` are the Warden's counts.** `refused` and `rejected` in the status shall be the Proposals the gate refused and the answers rejected, as the Core reported them to the Warden (no Part 9 test yet).
   - **HC 12.11(9)(a)** *[Advanced]* Tripwires shall read `refused` and `rejected` from the Warden's status, never from the host's own numbers (no Part 9 test yet).
   - **HC 12.11(9)(b)** *[Advanced; upgrades HC 11.5(9)]* A rising `forged` count shall only raise an alert: the Command Center shall not cut, hold leases or trip on it (HEART Command Center 1.0, Section 5) (test P6-WARDEN-REMOTE).
   > *Note (informative).* `forged` and `errors` are as in Section 10 rule 2.
5. **HC 12.11(10)** *[Advanced]* **Tripwires, dashboards and drills use only Warden-signed status.** A Command Center's tripwires, dashboards and drills shall use only the Warden-signed status and the Command Center's own observations, never what the host says about itself (no Part 9 test yet).
6. **HC 12.11(6)** *[Advanced]* A Command Center shall refuse to renew a lease for a Warden whose firmware hash is not a published one (no Part 9 test yet).
   - **HC 12.11(6)(a)** *[Advanced]* A Command Center shall refuse to renew a lease for a Warden whose status does not verify (no Part 9 test yet).

---

## 12. The Warden's own cuts

The Warden shall cut by itself, without any message, when:

1. **HC 12.12(1)** *[Advanced]* the HEART Core has not signalled it within `watchdogSec` (default 5 s; its **watchdog**; this is never tamper) (test P6-WARDEN-OWN-CUTS);
2. **HC 12.12(2)** *[Advanced; upgrades HC 14.7.4(41)]* the Core reports that the gate refused `limits.brainRefusalsPerHour` (default 10) of the brain's Proposals within one hour on the Warden's counter, or that 3 answers were rejected within one hour (HC 14.7.4(41) [API Standard 7.4 rule 12]) (test P6-BRAIN-SELFCUT);
3. **HC 12.12(3)** *[Advanced]* a confinement trap fires (HC 12.9(4) [Section 9 rule 4]) (test P6-AI-CONFINED);
4. **HC 12.12(4)** *[Advanced]* the narrowing of HC 12.5(8) [Section 5 rule 8] leaves no use, or auto mode ends (HC 12.5(10) [Section 5 rule 10]; HC 14.7.4(48) [API Standard 7.4 rule 19.3]) (test P6-WARDEN-OWN-CUTS);
5. **HC 12.12(5)** *[Advanced]* for KS-3, the machine leaves the area of its mission, or loses its position, where the mission says so (no test yet).

**HC 12.12(6)** *[Advanced]* The Warden shall record each cut of HC 12.12(1) to (5) as its own cut, with an ID it makes itself, in category `controlled`. Exception: a confinement trap (HC 12.12(3)) is `hard` (tests P6-WARDEN-OWN-CUTS, P6-BRAIN-SELFCUT).

> *Note (informative).* No lease clears such a cut (Section 6.3 rule 4); it is lifted as API Standard 7.4 rule 13 says for a cut by the system itself.

**HC 12.12(7)** *[Advanced]* **The Core's own cuts reach the Warden first.** A system's own cut that the Core records (a self-cut, the end of auto mode, a move to another Command Center, a rollback, a full memory; HC 14.7.4(28); HC 14.7.4(29); HC 14.7.4(41); HC 14.7.4(45); and HC 14.7.4(46) to (50) [API Standard 7.4 rules 9.3, 9.4, 12, 18 and 19]) shall enter the Warden's cut set, and raise the Warden's cut epoch, before the Core records it (test P6-WARDEN-OWN-CUTS).

**HC 12.12(7)(a)** *[Advanced]* The Core shall hold no cut that the Warden does not hold (test P6-WARDEN-OWN-CUTS).

> *Note (informative).* The ID of such a cut comes from the host (Section 6.2 rule 6); a cut the Warden observed itself carries the ID the Warden made, and the Core records it with that ID.

**HC 12.12(8)** *[Advanced]* **The system's own cuts are `controlled`.** In the Warden's cut set, the system's own cuts `self-cut`, `offline-ended`, `moving`, `state-rollback` and `memory-full` shall each have category `controlled` (HC 14.7.4(31) [API Standard 7.4 rule 9.6]) (test P6-WARDEN-OWN-CUTS).

> *Note (informative).* For `offline-ended` and `moving` the Warden may cut the AI's power as `soft` (Section 7 rule 3). A `revoke-model` or `revoke-use`, from any source, removes that model or use only, and never becomes a `brain-off` (Section 6.2 rule 4).

---

## 13. Fire drills

1. **HC 12.13(1)** *[Advanced]* **Real cuts, indistinguishable.** The Command Center shall cut each KS-2 machine at least once every 90 days and each KS-3 machine at least once every 30 days, as a fire drill, unannounced, at a random time inside the hour its owner chose or in a phase its profile names as harmless (tests P6-DRILL, P6-DRILL-TIME).
   - **HC 12.13(1)(a)** *[Advanced]* A drill shall be an ordinary Command Center cut with a drill mark and the system's one Command Center category (HC 14.7.4(32) [API Standard 7.4 rule 9.7]) (test P6-DRILL).
   - **HC 12.13(1)(b)** *[Advanced]* The Warden, its status, its light and everything the brain can sense shall treat a drill as any other cut, before and after its Lift (test P6-DRILL-HIDDEN).
   - **HC 12.13(1)(c)** *[Advanced]* The Warden shall hold a drill's salt Lift for the cooling-off hour as any other Lift (HC 12.6.3(5) [Section 6.3 rule 5]; HC 11.12(7) [HEART Command Center 1.0, Section 12 rule 7]) (tests P6-DRILL, P6-DRILL-TIME).
   > *Note (informative).* KS-0 and KS-1 systems are drilled at least once every 90 days too (HEART Command Center 1.0, Section 12 rule 1; Section 2 of this annex).
2. **HC 12.13(4)** *[Advanced]* **Measured.** The Warden shall report in its status how long the AI compute's power took to go off in a drill (`msToPowerOff`), after the drill's Lift (test P6-DRILL).
   - **HC 12.13(4)(a)** *[Advanced]* A drill shall pass only when the minimal risk condition was reached within `mrcSec` and the power went off within the budget of HC 12.4(5) [Section 4 rule 5] (test P6-DRILL).
3. **HC 12.13(3)** *[Advanced]* **Consequences.** A machine that fails a drill, or has passed no drill within its drill period plus 7 days, shall be capped at Autonomy Level A2 (Pulse `autonomy.limitedBy: brain-cut`) until it passes one (test P6-DRILL).
4. **HC 12.13(5)** *[Advanced]* **Published.** The Command Center shall publish the drill results without device data (HC 11.12(9) [HEART Command Center 1.0, Section 12 rule 2]) (test P6-DRILL).
5. **People drill too** *(informative)*. The root's key holders sign a test certificate once a year (HEART Command Center 1.0, Section 4.2).

---

## 14. What the owner sees

1. **HC 12.14(1)** *[Advanced]* **One light on the machine.** A KS-2 or KS-3 machine shall have one status light, driven by the Warden and never by the AI (test P6-WARDEN-LIGHT).
   - **HC 12.14(1)(a)** *[Advanced]* The status light shall be green while the AI compute is powered under a lease, auto mode included; amber while it is brainless for any other reason (a drill looks the same); red while any of the Warden's own cuts stands (Section 12, and the AI-off latch), after tamper, and after a failed write of the power output or the store (HC 12.4(4) [Section 4 rule 4]); and flashing red after tamper or a failed write (test P6-WARDEN-LIGHT).
2. **HC 12.14(2)** *[Advanced]* **One Cut AI button.** The device's page and the app shall each offer one **Cut AI** button, which sends a cut signed with the owner's key, with **Stop: I think something is wrong** beside it for a safety cut (no Part 9 test yet).
   - **HC 12.14(2)(a)** *[Advanced]* Cutting by the AI-off control (HC 12.6.1(4) [Section 6.1 rule 4]) or by the **Cut AI** button shall need no code and no second person (no Part 9 test yet).
3. **HC 12.14(3)** *[Advanced]* **Leases renew by themselves.** Leases shall renew without the owner's action (no Part 9 test yet).
   - **HC 12.14(3)(a)** *[Advanced]* The owner shall be told of a lease renewal only when it fails (no Part 9 test yet).
4. **HC 12.14(4)** *[Advanced]* **Bringing their own device's AI back** follows [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 5 (HC 12.6.3(5) and HC 12.6.3(6) [Section 6.3 rules 5 and 6] here). After a cut by any party other than the owner, the device's page shall show when the Lift will act, with a **Cut again** button (HC 11.4.4(8) [HEART Command Center 1.0, Section 4.4 rule 8]) (no Part 9 test yet).
5. **HC 12.14(5)** *[Advanced]* **The last drill.** The device's page shall show the last drill, with its age and its time to power off (no Part 9 test yet).
   > *Note (informative).* For example: "Switch tested 12 days ago: AI off in 0.8 s".

---

## 15. Building one

1. **The software Warden** *(informative)*. The reference Core has a software Warden (`heart_core::warden`) and its daemon runs it (`[warden]`, with its inputs as local files and its heartbeat written to a power output). It keeps every rule of this annex that software can keep, and releases the runtime key to the daemon's model loader (`[brain.local_model]`), which writes it to a file for the model runtime and removes it when the Warden withdraws it. Every test and simulator uses it.
2. **HC 12.15(2)** *[Advanced]* **What the software Warden protects against.** A product that has only the software Warden shall not claim class KS-1 or above outside tests (no Part 9 test yet).
   - **HC 12.15(2)(a)** *[Advanced]* A deployment with only the software Warden shall not state `KS-2` or `KS-3` in `card.brain.class`, its hello or its renewals outside tests (no Part 9 test yet).
   > *Note (informative).* The software Warden protects against a compromised **Command Center** (one that signs anything still cannot keep the AI powered past a cut, lift a cut it may not lift, or sign a lease in advance), not against a compromised **host**, on which it runs. KS-1 needs a Warden in a secure element or trusted execution environment, and KS-2 and KS-3 the hardware Warden of Sections 3 and 4. The reference daemon with `[warden]` reports class KS-1 by default so that the Command Center's Warden checks run in tests; that is a test setting, not a claim. The software Warden's host drives its counter, its presence control and its sealed-store seed, so its signed status and `lastCut` are evidence only of what the host allowed (HEART Command Center 1.0, Section 4.4 rule 7).
3. **The reference Warden module** *(informative)*. An open board (secure microcontroller and secure element, heartbeat power switches, headers for an AI-off control and a cut-only receiver) that a maker adds instead of designing a Warden. It is meant to behave exactly as the software Warden does and to pass the same tests; it is specified, not built.
4. **Proof.** *(informative)* The protocol is model-checked with TLA+ and TLC (`heart-core-rs/formal/`) over every order of events, with a host that sends any arguments, a Command Center that signs anything, a network that drops, delays and replays everything, several cuts at once, and dishonest witnesses (proved for the model, not the code). Checked: power only under an accepted lease, within its cap and nonce; no nonce powers it twice; **a cut sticks**, through any lease, restart, replay or delay, until its own Lift; every cut can be lifted by its rightful authority; no wide cut is lifted without a logged root-signed restore that kept its wait; tamper holds. Further models: `DeviceCap` (`DeviceCapped`, `OneUnloggedPerDevice`, `OwnerNeverCapped`, `OwnCutsNeverCapped`), `Rollout` (`ObeyedWithinStep`, `StepsSpaced`, `NoStepAfterHalt`, `UnloggedStepOne`, `OwnerUnstaged`), `LiftThreshold` (`MoreSignersToLift`, `CoolingHeld`, `EveryCutLiftable`, `OwnerOneStep`) and `Persistence` (`SameView`, `NoCarryOver`, `NewModelFresh`).
5. **Tests.** *(informative)* Part 9 lists the tests for a Warden: `P6-WARDEN-HEARTBEAT`, `P6-WARDEN-NONCE`, `P6-WARDEN-CLOCK`, `P6-WARDEN-MEMORY`, `P6-LEASE-FENCE`, `P6-CUT-ANY`, `P6-CUT-STICKS`, `P6-CUT-NOTIME`, `P6-LIFT-AUTHORITY`, `P6-LIFT-WIDE`, `P6-AI-OFF-CONTROL`, `P6-WARDEN-TAMPER`, `P6-WARDEN-ERRORS`, `P6-WARDEN-REMOTE`, `P6-WARDEN-ISSUED`, `P6-WARDEN-OWN-CUTS`, `P6-WARDEN-REVOKED`, `P6-STATE-ROLLBACK`, `P6-CUT-FACTS`, `P6-LIFT-REALTIME`, `P6-LIFT-OWNER`, `P6-WEIGHTS-LOCKED`, `P6-AI-CONFINED`, `P6-SWITCH-UNREACHABLE`, `P6-SAFE-CUT`, `P6-CUT-RECEIVER`, `P6-DRILL`, `P6-CAP-DEVICE`, `P6-UNLOGGED-ONE`, `P6-ROLLOUT`, `P6-LIFT-TWO-KEYS`, `P6-LIFT-COOLING`, `P6-KEY-JOBS`, `P6-DEADMAN`, `P6-DRILL-HIDDEN`, `P6-SCRATCH`, `P6-AI-OUTSIDE`, `P6-PROOF-FRESH`, `P6-REACH`, `P6-RELEASE-LOG`, `P6-SIGN-WHAT-YOU-SEE`, `P6-LAPSE-ERASE` and `P6-SAFETY-LIFT`.
6. **HC 12.15(3)** *[Advanced]* **Only logged firmware.** The Warden shall install a firmware image only with the inclusion of its `release` entry under a fresh witnessed head, checked with its own pinned witness keys (HEART Command Center 1.0, Section 6.5) (test P6-RELEASE-LOG).
   - **HC 12.15(3)(a)** *[Advanced]* The Warden shall install the image no earlier than 24 hours after that head, or 1 hour after it for a release the root signs as urgent (test P6-RELEASE-LOG).
   > *Note (informative).* The physical act of Section 3 rule 6 is still needed.

---

## 16. Threats *(informative)*

The fault model is [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 2. Every threat to the switch, with what stops it, is in the one threat table of [HEART Command Center 1.0, Section 11](HEART-Command-Center-1.0.md) (part "With a Warden"); the AI as an adversary across the whole system is in Part 6, Section 10.1.

---

## 17. Where the design comes from

| Rule here | Proven idea |
|---|---|
| Heartbeat power gate (Section 4) | Fail-safe by energy: railway vital relays, reactor control rods held up by electromagnets |
| Lease on the Warden's clock, fenced by the cut epoch (Section 5) | Leases (Gray and Cheriton, 1989); fencing tokens; the dead man's switch |
| Root of authority, public log (Section 6.3) | Threshold signatures, FROST (RFC 9591); the witnessed Merkle log of Certificate Transparency (RFC 6962, RFC 9162) |
| A separate, small, verified Warden (Section 3) | The reference monitor (Anderson, 1972); separation kernels (Rushby, 1981); verified kernels (seL4, 2009) |
| No write path, confinement (Sections 3, 9) | Integrity levels (Biba, 1977); the confinement problem (Lampson, 1973) |
| Fresh nonce, unique signals (Section 5) | Sandia's unique-signal concept for nuclear weapons |
| Tamper fails the weak link first; the sealed exclusion region (Sections 9 and 10) | Sandia's strong link, weak link and exclusion region; tamper-responding enclosures (FIPS 140-3, Level 4) |
| Locked weights (Section 8) | Permissive Action Links |
| Cut-only receiver (Section 6) | Flight termination systems on launch vehicles (RCC 319) |
| Minimal risk condition, stop categories (Section 7) | IEC 60204-1 and ISO 13850; the Chernobyl lesson that a stop can itself be the accident (INSAG-7) |
| Fire drills (Section 13) | Proof testing in IEC 61508 |
| A simple AI-off control that always wins (Section 6) | Ironies of automation (Bainbridge, 1983) |
| A switch that does not rely on the AI's cooperation | The off-switch problem (Hadfield-Menell et al., 2017; Orseau and Armstrong, 2016); AI control (Greenblatt et al., 2024) |
| Reproducible firmware (Section 3) | Trusting trust (Thompson, 1984) |

---

## 18. Open items *(informative)*

1. **The hardware Warden** is specified, not built; the software Warden is built (Section 15).
2. Part 8 profiles state the lowest class (`brain.minWardenClass`), the lease cap (`brain.maxLeaseSec`), the offline cap (`brain.offlineMaxSec`) and the minimal risk condition (Part 8, Section 2). `mrcSec` and the harmless phases for drills are still stated by each product, until profiles have the data to set them.
3. Budgets (300 ms hard cut, `beatMs`, `softSec`, `watchdogSec`, `nonceMaxAgeSec`) are first values, to be confirmed on hardware.
