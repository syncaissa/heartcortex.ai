# HEART-CORTEX Warden

**The kill switch in hardware: a small guardian that holds the AI's power, and lets go unless it is told to hold on**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.0 Candidate
**Track:** Track 3 only (Stop 3B, and Stop 3C for machines): all of it, if your product runs an AI model on the device itself.

> **Status:** HEART-CORTEX 1.0 Candidate. Normative annex to [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), except "In one minute", "At a glance" and Sections 16 to 18 (informative). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, Path to 1.0 final).
> **Conformance language:** MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are used as in BCP 14 (RFC 2119, RFC 8174) when, and only when, they appear in capitals. Sections marked *(informative)* contain no requirements.

This annex holds the hardware switch's exact rules, which make precise [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 3 (KSR-50 to KSR-58). **Maturity:** the software Warden is built in the reference Core and its daemon (Section 15); the hardware Warden is specified, not built.

---

## In one minute *(informative)*

A machine that carries its own AI model must be able to lose that AI whatever the AI, the network or the machine's main software want. Software alone cannot promise that: code that runs on a processor can change what that processor does. So the switch lives on a separate chip, the **Warden**.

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

---

## 2. Classes: how much each product needs

A product MUST state its class, KS-0 to KS-3, in `card.brain.class` ([`card.schema.json`](schemas/1.0/card.schema.json)). Its [Part 8](HEART-Part-8-Product-Fit-1.0.md) profile may require a higher class (`brain.minWardenClass`), never a lower one. The host MUST state the class to the Command Center as member `class` in its hello and in every renewal body (absent means `KS-0`; HEART Command Center 1.0, Sections 2 and 3). The classes, and the sections of this annex each requires, are in [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 8: KS-0 the brain only in the cloud; KS-1 a model on the device at A2 or below and nothing physical; KS-2 a model on the device at A3 or above, or any physical system with one; KS-3 hazardous, mobile, or long out of reach. A product of a class MUST meet every item its row names. A product that is unsure MUST pick the higher class.

---

## 3. The four parts and what may touch what

1. **The Warden is separate.** For KS-2 and KS-3 it MUST be its own chip, with its own crystal, its own power supply from the machine's always-on rail, and its own secure element. For KS-1 it MAY be a trusted execution environment or secure element beside the host.
2. **The Warden is small.** It MUST do only what this document says: check leases and cuts, keep time, hold the power gate and the model key, watch for tamper, sign its status, run drills. It MUST have no general network stack and no dynamic memory. Its code SHOULD be small enough to verify formally, and its source MUST be published.
3. **The brain has no write path.** The brain MUST NOT have a write path to the Warden, the HEART Core, the host, their keys, clocks, logs or firmware. Information flows from the HEART side to the brain, never the other way, except proposals through the Core's API.
4. **The host is a relay, and supplies nothing.** It MUST carry leases, cuts and lifts to the Warden unchanged, and the Warden's status out. **The host supplies the Warden no keys and no time.** The Warden MUST check every signature itself, with its own pins (rule 8), and MUST count time only on its own clock (Section 5 rule 6). It MUST refuse a request from the host that names a key, a time or a limit.
5. **The controller keeps the machine safe** with or without the AI and with or without HEART. The AI's actions MUST reach it only after the HEART gate approved them.
6. **Reprogramming the Warden needs a physical act.** Reprogramming MUST need a physical act at the machine (a jumper, a key switch, or a service port that is fused off in production) as well as an image signed by the maker and logged as a release (Section 15 rule 6).
7. **Reproducible firmware.** The Warden's firmware MUST be built reproducibly, by at least two independent parties, and its SHA-256 MUST be published in the Command Center's log and in `card.brain.warden.firmware`. The Warden MUST report the hash it booted (Section 11).
8. **The Warden holds its own pins.** It MUST keep, in its own store (Section 6.2), everything it trusts:

   | Pin | What it is |
   |---|---|
   | Command Center keys | The lease, cut and lift keys of the system's Command Center (API Standard 7.4 rule 17) |
   | Root | If the owner pinned a root: the root group key, its witness keys with their `witness` certificates, and `minWitnesses`; a head counts only signatures by certified witness keys, and a newer certificate for a pinned witness key, from a renewal reply, is added only when root-signed and logged, never adding a key (API Standard 7.4 rule 16) |
   | Former Command Center | After a move, the old Command Center's lift key and the IDs of the cuts in force at the move, whose Lift stays bound to it (API Standard 7.4 rule 18) |
   | Cut authorities | Each authority's key and its scopes (API Standard 7.4 rule 8), including the owner's cut key |
   | Owner | The owner's presence credential, so the Warden can check the owner's part of a Lift itself |
   | Facts | The system's ID, owner, fleets, profiles, maker, models and uses, from its configuration: what every scope is matched against (API Standard 7.4 rule 9.2) |
   | Limits | `restoreNeedsOwner`, the class, the caps of Section 5 rule 5, and the per-system cap on cuts from others: 4 in 24 hours, 10 in 30 days, 40 in 365 days, or the lower numbers of the product's Part 8 profile (API Standard 7.4 rule 11.1); firmware constants, like the caps |

   The pins are written when the Warden is provisioned, with the owner present. They MUST change only by a signed **pin change** with the owner's proof of presence: a move to another Command Center (API Standard 7.4 rule 18), a key rotation (rule 9), or a change of root or cut authorities (rules 16 and 8). The Warden MUST check the pin change itself, including the presence: an assertion from the owner credential it pinned, or its own wired presence control, never the Core's word. A message from the host MUST NOT change a pin, and the caps MUST change only by new firmware (rule 6).
9. **Key rotation.** The Command Center MUST replace one of its pinned keys (API Standard 7.4 rule 17) only with a **rotation statement** signed by the **old** key of that job:

   ```
   { "rotation": { "type": "rotation", "purpose": "lease" | "cut" | "lift" | "answer" | "decision",
                   "old": <the key pinned for that job>, "new": <the new key>, "at": <time>, "overlapSec"?: 0..3600 },
     "signature": <the old key's signature, type "rotation">,
     "certificate"?: <a signer certificate for that same job naming the new key> }
   ```

   The signature is over `"HEART-v1/rotation"`, a zero byte, and the canonical JSON of `rotation`, whose `type` must be `rotation`. The owner approves the rotation in person: the host relays it in the body of `PUT /heart/v1/brain/command-center` as member `rotations` (one statement per key that changes), with the pinned Command Center's `url`, the full set of `keys` after the rotation, and the owner's proof of presence over that body. The Warden MUST accept it only when all of these hold, each checked by itself:
   1. the owner's presence, verified against the owner credential it pinned, or its own wired presence control;
   2. every pinned key that changes has exactly one statement, whose `old` is the key the **Warden** pinned for that job (never one the host names), whose `new` is the key in the approved body, and whose signature verifies under `old`;
   3. under a pinned root, the statement carries a certificate for that job naming the new key, signed by the root, in the public log, whose window holds the statement's `at`, checked on the Warden's trusted time (Section 5 rule 1);
   4. the statement's `at` is later than that of every rotation it accepted before (kept in its store), so an old statement is never played again.

   Then the new key replaces the old one in its pins, and no cut is recorded. For `overlapSec` (default 600, at most 3600) on the Warden's own counter, ending at a restart, the old **lease** and **cut** keys still count beside the new ones, so a lease or cut in flight is not lost; the old **lift** key never counts again. A statement for the `decision` key (the Command Center's and the Hub's) changes no Warden pin. **Anything else (a statement signed by another key, for a key the Warden did not pin, without the owner's presence, without the certificate a root asks for, or older than the last one accepted, or a key that changes without a statement) MUST be refused and counted as an error in the status (`errors`), never as tamper.** The Core checks the same with its own pins; a rotation happens only when both accept it. A move (API Standard 7.4 rule 18) carries no rotations.
10. **The AI is outside its switch** (API Standard 7.4 rule 23). A brain, or an AI agent of any kind, MUST NOT be part of the Warden's trusted base: the Warden, its keys, pins, clock, store and log, and every channel that carries a lease, cut, Lift or pin change to it. A brain MUST NOT have a write path to any of these, directly or through a tool, a host process, a bridge or an AI assistant. The Warden MUST tell the brain only that it has no power, the same way for every reason: never why, and never whether a cut is a drill. An evaluation of a model's behaviour MUST NOT relax any rule of this document.

---

## 4. The heartbeat and the power gate

1. **De-energise to trip.** The AI compute's power MUST pass through a switch that stays closed only while the Warden's **heartbeat** keeps arriving: the Warden toggles its output every 100 ms (`beatMs`) while power is allowed, and the switch's circuit checks the toggling (for example a charge pump that needs a square wave between two frequencies). The output MUST be a heartbeat, never a level. A steady high, a steady low, a wrong frequency or no Warden power MUST each open the switch.
2. **Two missed beats open the gate.** When two beats in a row are missed, the gate MUST open and the AI lose power, so a Warden or host that hangs, crashes or is killed cuts by itself within three beat periods.
3. **The Warden MUST beat only while all hold:** a valid lease (Section 5); no cut in force that covers everything the lease names (Section 6); no tamper (Section 10); its self-tests pass; its store has been read and checked (Section 6.2 rule 3); and the HEART Core has signalled it within `watchdogSec` (default 5 seconds).
4. **A failed write is a cut.** If the Warden cannot write its heartbeat, or cannot save its store, it MUST record a hard cut, stop beating, and raise an alarm in its status and on the machine's light (Section 14).
5. **Budget.** From the moment the Warden decides to cut, the AI's power MUST be off within the `card.brain.warden` budget: 300 ms (a design target, Section 18 item 3) for a hard cut (two missed beats and the gate). A controlled cut adds the profile's `mrcSec` (Section 7).
6. **Two switches for KS-3.** KS-3 machines MUST put two independent switches in series, each driven by its own heartbeat, so that one switch stuck closed cannot keep the AI powered (1oo2). The Warden MUST test each switch at start and at every drill, and MUST refuse to power the AI if either fails to open.
7. **No bypass.** The AI compute MUST have no other source of power. A product MUST NOT provide a jumper, setting or service mode that powers the AI without the Warden.

---

## 5. The lease, as the Warden checks it

The Warden MUST power the AI only under a lease ([`brain-lease.schema.json`](schemas/1.0/brain-lease.schema.json)) that passes **every** check below (API Standard 7.4 rule 3). Otherwise it MUST treat the lease as absent.

1. **Signed by a key it pinned.** By the lease key of its Command Center, in the Warden's own pins (Section 3 rule 8); when a root is pinned, that same key with a signer certificate for `lease` ([`signer-certificate.schema.json`](schemas/1.0/signer-certificate.schema.json)) in the public log, whose window contains the lease's `issuedAt` and has not ended on the Warden's **trusted time**, and the lease's `scope`, which it then requires, inside the certificate's scopes (API Standard 7.4 rules 3.4 and 16). The Warden's **trusted time** is its own time floor: the newest `at` of a witnessed head in a message it accepted, advanced by its monotonic counter, kept in its store. The signature is typed `"HEART-v1/lease"` (API Standard 7.4 rule 17). The Warden MUST check every signature and proof itself.
2. **For this Warden.** `lease.warden` is this Warden's key and `lease.system` its system, and the lease names only models and uses in the system's facts (Section 3 rule 8).
3. **Fresh.** `lease.nonce` is a nonce this Warden issued in its status within the last `nonceMaxAgeSec` (default 600), not used before. Each status carries a new nonce. So no lease can be signed in advance, saved, replayed or moved to another machine.
4. **Under the current cut epoch.** `lease.cutEpoch` equals the Warden's own cut epoch (Section 6.2), so a lease signed before a cut, or in flight when a cut arrives, is refused.
5. **Within the cap.** The Warden counts a lease for at most the cap written into it at manufacture for its product profile (`maxLeaseSec`, at most 300 seconds for KS-2, KS-3 and any physical system), and `offline.maxSec` for at most the profile's offline cap. A lease that asks for longer MUST be clamped to the cap, not refused (API Standard 7.4 rule 3). Only new Warden firmware, installed by the physical act of Section 3 rule 6, raises either cap.
6. **Not run out, on the Warden's own clock, and not dated ahead of it.** The Warden counts from when it accepted the lease, on its own crystal and its **monotonic counter**, which never goes backwards across resets and power loss. The host's clock and the wall clock MUST NOT be used. A power loss ends the lease. It MUST refuse a lease whose `issuedAt` is more than 5 minutes (the window witnesses allow a head's time) ahead of its trusted time (rule 1), whenever that is known (API Standard 7.4 rule 3.3). A witnessed head that the lease itself carries in its certificate's log inclusion, verified under the Warden's pinned witness quorum, is trusted time for this check, and the Warden raises its floor to it once it accepts the lease; a head that does not verify never moves the floor. It keeps the `issuedAt` of the last lease it accepted, moved only by an accepted lease: a refused lease, however far ahead it is dated, changes nothing and never locks out a later honest lease. Under a pinned root it MUST also refuse a lease whose `issuedAt` is more than 10 minutes older than that, so an old lease signed under a certificate that still holds cannot follow a newer one. These two are the Warden's lease time rules; it never reads the host's clock.

   A lease the Warden accepts and the Core refuses on a check only the Core makes (the answer certificate, API Standard 7.4 rule 5) powers the AI, but no answer under it is used: the Core stays brainless, and the next renewal brings a lease both accept. No one counts on the Warden for the Core's answer checks.
7. **A lease never removes a cut.** The Warden MUST use a lease only for the models and uses that no cut in its cut set covers. When a `brain-off` stands, or cuts cover everything the lease names (every model it names revoked, by `revoke-model` or a `model:` scope, or every use), the Warden MUST cut the AI's power as for a lapse and end the lease it holds; after the cut's Lift only a fresh lease powers it again (API Standard 7.4 rule 9.3). A lease never clears the Warden's own cuts (Section 12).
8. **Narrowing enforced.** The lease's uses, its countersign rules and its `offline.stepDown` MUST be enforced by the Warden: it tells the Core which uses are allowed now, and the Core asks the AI nothing outside them. The runtime's own signature (rule 9) is enough for a use only where the lease's `countersign` says `lease`, or in auto mode (rule 10); never for `propose` or `plan`. When the narrowing reaches no uses, the Warden MUST record its own cut (Section 12).
9. **Local models.** The Warden MUST release the weight key (Section 8) and the model's **runtime key**, which signs its answers (API Standard 7.4 rule 6), only while a valid lease names that model with `local: true`, its version and its file's `sha256`, and only after the loader has hashed the model file and found that value. On a system with a Warden only the Warden releases the runtime key; the Core alone never can. The loader, on the host, MUST:
   1. hashes the model file with SHA-256 before it loads it, and again whenever the file changes;
   2. reports the model's ID, version and the hash (lower-case hex) to the Warden, once for each lease;
   3. loads the model, and hands the runtime key to the model runtime, only while the Warden releases it, and removes the key from the runtime at once when the Warden withdraws it.

   The Warden MUST accept the measurement only for a model that a lease it holds names with exactly that hash, and that no cut covers; any other measurement is refused and counted as an error, and no key is released. The runtime key is derived from the Warden's own secret, the lease and the measured hash, and changes with each lease. The Warden reports the measured model (`model: {id, version, sha256}`) in its status while the key is out. The runtime key MUST be withdrawn at once at every cut, a revocation of that model, the end of the lease or of auto mode, a power cut and tamper; a new lease then needs a new measurement.
10. **Auto mode** (API Standard 7.4 rule 19). When a lease runs out on its counter, the Warden goes **offline** instead of cutting only when all hold: the host reported the link lost with auto mode turned on by the owner (a report that names no time and no limit); the lease has an `offline` block; and some use is left. Offline, the Warden MUST NOT keep the AI powered for more than `offline.maxSec`, clamped to its own offline cap (rule 5), counted on its own counter from the end of the lease; its uses are at most `offline.uses` (within the lease's uses), narrowed by `offline.stepDown` on its own counter. Auto mode MUST end, and the Warden MUST record its own cut `offline-ended` (Section 12), at the first of: the clamped time is up, no use is left, the host reports the link back, or a lease arrives (which then names an older cut epoch and is refused). The Core records the same cut with the Warden's ID, lifted as API Standard 7.4 rule 13 says for a cut by the system itself. A Warden whose offline cap is 0 has no auto mode.
11. **A lease policy that a person approved.** A lease that carries `policy` MUST be accepted only when `expiresAt` is at most 30 days after `approvedAt` and has not passed on the Warden's trusted time (rule 1); while the Warden has no trusted time this is not checked. Once the Warden has accepted a lease with `policy` from its Command Center, it MUST refuse that Command Center's leases without one (API Standard 7.4 rule 3.5).
12. **A policy proven fresh, and signed by people.** Under a root, the Warden MUST count the log proof of a lease's policy only under a witnessed head at most 1 hour older than its own trusted time, checked with its own pinned witness keys (API Standard 7.4 rule 10.6). The first lease under a new `policy.id` carries `policyProof`; the Warden MUST check the policy entry's inclusion, each person's signed approval over the digest of the policy's canonical action and each `passkey` entry's inclusion itself, keeps the `policy.id` as proven, and once it has accepted one, refuses a new `policy.id` without it (API Standard 7.4 rule 3.5). Root and witness keys stay pinned in its firmware; the root rotates them (API Standard 7.4 rule 16).

---

## 6. Cuts and lifts

### 6.1 Cutting: any one way is enough

The Warden MUST cut on the first of these that is valid. None needs any other.

1. **Silence.** The lease runs out on the Warden's clock. This ends the lease; it is not a cut, and needs no Lift. A fire drill is not silence but a Command Center cut, kept as any other until its Lift (API Standard 7.4 rule 9.7).
2. **A signed cut over the network** ([`brain-signal.schema.json`](schemas/1.0/brain-signal.schema.json)), relayed by the host, from the Command Center's cut key, any cut authority the Warden pinned, the owner's cut key, or a key certified for `cut` under its root (API Standard 7.4 rule 8).
3. **The cut-only receiver** (required for KS-3, recommended for KS-2). A separate receiver wired straight to the Warden, with its own antenna and power (LoRa, satellite messaging, cellular SMS or a broadcast). It MUST accept only signed cuts and broadcasts, and MUST NOT carry a lease, a Lift or a pin change, so it needs no pairing.
4. **The AI-off control** (required for KS-2 and KS-3). A button or switch on the machine, wired to the Warden, that a person can reach. It MUST latch, and the latch is a cut in the cut set (`ai-off`). Releasing it does not bring the AI back: that needs its Lift with the owner present at the machine (Section 6.3 rule 4) and a new valid lease. It is separate from the emergency stop: it stops only the AI and lets the machine reach its minimal risk condition. A machine that can move MUST have AI-off controls on at least two sides that a person can reach, and a KS-3 machine also a wireless AI-off handset or the cut-only receiver.
5. **A relay.** A peer, Gateway or any device passes on a signed cut unchanged.
6. **A broadcast.** One signed `brain-off` cut with a `broadcast` scope instead of a system, from a cut authority or root key whose scopes cover it, offered until its `notAfter`; anyone may repeat it.
7. **Its own rules** (Section 12) and **tamper** (Section 10).

### 6.2 The cut set: the Warden's own memory

1. **No time check.** A cut whose signature verifies, whose signer may cut this system, and whose `id` the Warden has not seen MUST be applied at once, whatever its `at` says, on the Warden's own clock or none (API Standard 7.4 rule 9.1).
2. **Authority from the signer.** The Warden MUST obey a cut only when the system's facts, from its own pins, fall inside both the cut's `scope` and the signer's pinned or certified scopes (API Standard 7.4 rule 9.2). A fact the pins do not state matches no scope. Under a root, it MUST refuse a broad cut signed by the Command Center's cut key (API Standard 7.4 rule 10.1). A certificate for `cut` counts only while its window holds the cut's `at` and its `notAfter` is less than 30 days before the Warden's trusted time, and the Warden keeps a revoked serial until then (API Standard 7.4 rule 16).
3. **Its own store.** The Warden MUST add the cut to its **cut set** and raise its **cut epoch** by one. It MUST keep the cut set, the epoch, the seen cut and lift IDs per signer, the limit records and time floor, the record of cuts from others and the unlogged slot (rule 8), the held Lifts (Section 6.3 rule 5), the epoch of the released scratch key (Section 8 rule 4), the revoked serials with their `notAfter`, the witness certificates it took from renewal replies, its pins (Section 3 rule 8), the tamper record, the AI-off latch, drill failures, its counter, and the generation of the Core's saved state (API Standard 7.4 rule 9.3) in a store protected by a MAC under its own key and by a monotonic counter, so that a restart or power loss forgets nothing and an old copy cannot be put back. The Warden MUST power nothing until it has read that store and its check passed. **A store that fails its check is tamper** (Section 10).
4. **Narrow cuts stay narrow.** `revoke-model` and `revoke-use` MUST cover that model or use only, and MUST NOT become a full cut. `brain-off` covers everything.
5. **Wide cuts.** Under a root, every cut by a cut authority (a pinned authority, a certified cut key, the root key) is wide, whatever its scope, `device:` included. A wide cut without a valid log proof under a fresh witnessed head (at most 1 hour older than the Warden's trusted time, API Standard 7.4 rule 10.6), or beyond its signer's limits, is provisional: it lapses after 24 hours on the Warden's clock unless its logged version arrives (API Standard 7.4 rules 10 and 11). The Command Center's cuts and tripwires, with or without a root, and without a root every cut but the owner's and the system's own, MUST lapse 24 hours after the Warden heard them, at most one per signer key in 30 days (API Standard 7.4 rule 10.5). Under a root it MUST obey at most one unlogged wide cut in 30 days, whoever signs (API Standard 7.4 rule 11). Every broad `hard` cut, the owner's included, and every `hard` cut by a cut authority MUST be carried out as `controlled` (Section 7 rule 3).
6. **IDs per signer.** The Warden MUST keep the seen IDs per signer key: only the same signer's repeat is a duplicate, and an ID in force from another signer is refused without being recorded (API Standard 7.4 rule 9.4). It makes the IDs of the cuts it observed itself from its seed. A cut the host reports as the system's own (the Core's self-cut, a rollback, API Standard 7.4 rule 9.6) carries the host's ID, kept under the system's own name, so it spends no signer's ID; one in force from another signer is refused with `409`.
7. **Confirmations.** It MUST count a confirmation only for a wide cut that another cut authority made, and MUST refuse every other with an error and no change (API Standard 7.4 rule 10.4).
8. **Cuts from others are capped.** The Warden MUST obey at most 4 cuts in any 24 hours, 10 in any 30 days and 40 in any 365 days from all signers together other than the owner, the root key and the system itself (its own cuts and the Warden's), or the lower numbers its firmware holds for the product's profile. It MUST keep the record on its own counter, in its store, and MUST refuse a cut beyond the cap with `409 conflict` and `cap: "device"`, without recording its ID (API Standard 7.4 rule 11.1). No host message changes the numbers. A drill ended by its salt comes off the count for the first 2 drills in any 30 days, and the Warden counts drills ended by their salt in its status (`drills`); a drill ended by its salt never counts as the Command Center's one lapsing cut (API Standard 7.4 rule 9.7).
9. **Broad cuts in steps.** The Warden MUST obey a broad cut from anyone but the owner only at the step its own bucket and the cut's `rollout` proof allow, checked by itself with its pinned witness keys and its own copy of the bucket rule; a system the step does not reach records nothing and leaves the ID unseen (API Standard 7.4 rule 9.8).
10. **Counted cuts only when counted.** Under a root, the Warden MUST treat a wide cut, or a step of a broad cut, as lasting only when its `reach` proves the system's salted ID hash in the entry's `reachRoot`, checked by itself; otherwise it is provisional (API Standard 7.4 rule 9.9). It MUST also take at most 10 switch messages a minute from one source that is not its Command Center (API Standard 7.4 rule 15).

### 6.3 Lifting: one cut, by its rightful authority

1. **Only a Lift.** The Warden MUST remove a cut from its cut set only on a Lift ([`brain-lift.schema.json`](schemas/1.0/brain-lift.schema.json)) that names that cut's ID, signed by the authority API Standard 7.4 rule 13 names for the cut's recorded signer, with the owner's part where the table asks for it, checked against the owner credential the Warden pinned. A lease, a restart, a pin change or a host message MUST NOT remove a cut.
2. **Checked by the Warden itself.** For a wide cut the Warden MUST check everything of API Standard 7.4 rule 14 itself, the wait counted from its own table (never the log's) from the witnessed head that holds the restore. Under a root, it MUST also check that every Lift beyond the exceptions of API Standard 7.4 rule 13.1.3 carries `liftLog` under a fresh witnessed head, with its own pinned witness keys and its own trusted time, and MUST start the hour only once it holds that proof (API Standard 7.4 rule 10.6). Otherwise the cut stays.
3. **After a lift** the cut leaves the cut set; the epoch MUST NOT go down. The AI MUST be powered again only under a new valid lease (Section 5).
4. **The Warden's own cuts** (the AI-off latch, tamper, its watchdog and its other rules of Section 12, the end of auto mode, a full memory, a rollback) are kept apart from the leases: a lease or a message from the host MUST NOT clear one. They are lifted as API Standard 7.4 rule 13 says, except that the AI-off latch (`ai-off`) and a tamper cut (`tamper`) need the Command Center's lift key and the owner in person, with presence the Warden checks itself (its own wired presence control, or an assertion from the owner credential it pinned, over that Lift; never a pinned owner key's signature or a host flag). A tamper cut also needs the inspection record of Section 10 rule 5 in the Lift's `review`. Power never comes back while one of them stands, whatever the host sends (Part 9, `P6-WARDEN-OWN-CUTS`).

   **Resetting the AI-off latch and releasing after tamper.** Beside the Lift, the latch is reset, and a Warden that recorded tamper is released after its inspection (Section 10 rule 5), only with the owner present: its own wired presence control pressed within its window, or an assertion from the pinned owner credential over the operation `warden:reset-ai-off` or `warden:release-tamper` with the arguments `{"warden": <the Warden's key>, "nonce": <a nonce from the Warden's signed status>}`. The nonce must be one this Warden issued, unused and within `nonceMaxAgeSec`, and is used up when the presence counts, so a proof counts once and a host that relayed it cannot replay it. Neither restores power by itself: the cut's Lift and a new valid lease are still needed. **Stated limit:** the Warden checks the assertion's relying party (`card.presence.rpId`) only when the SHA-256 of that ID was configured at provisioning; otherwise an assertion from a pinned credential counts for any relying party.
5. **Two parties, then an hour.** The Warden MUST apply a Lift only when it holds every signature and part the row of API Standard 7.4 rule 13 asks for, the owner's presence checked by itself, and then only after holding the complete Lift for 1 hour on its own counter, if the cut still stands (API Standard 7.4 rule 13.1). The hour survives restarts and power loss in its store; a copy of the Lift changes nothing; a new cut during the hour stays. It MUST hold at most 16 Lifts and MUST refuse a 17th with `409 conflict`. Where people approved the Lift, it MUST check their signed approvals itself (each challenge the digest of the Lift's canonical action, each credential's `passkey` entry logged, no two approvals nor an approval and the proposer from one account; API Standard 7.4 rule 13). The exceptions are those of rule 13.1 (summary: [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 5). A drill ended by its salt needs no owner's part, but the Warden holds its Lift for the hour as any other (API Standard 7.4 rule 9.7).
6. **A safety cut needs two parties.** The Warden MUST treat as a safety cut every cut with `safety: true`, its own and the system's own cuts for a detected tamper or fault (all but `offline-ended` and `moving`), and every Command Center tripwire. It MUST apply a Lift of the owner's safety cut only with the owner's part and a second party (a second owner credential, or a person at the Command Center whose signed approval the Lift carries), an hour after the second approval; or, where the Card states that no second owner credential is enrolled, with the owner alone after 24 hours on its own counter (API Standard 7.4 rule 13.2).

---

## 7. A cut never causes harm

1. **Every product profile MUST name its minimal risk condition** and the time the controller needs to reach it, `mrcSec` (for example: hover then land; pull over; park the arm; hold the last safe setting). The controller reaches it **without** the AI and **without** HEART, and test `P6-SAFE-CUT` proves it for every phase the profile lists.
2. **Three categories of cut** (`cut` in the signal):

   | Category | What happens | When |
   |---|---|---|
   | **soft** | The AI stops proposing and loses its lease; the Core goes brainless (Core Standard 7.8); nothing physical changes. Power stays on for `softSec` (default 10), then goes off unless a new lease arrives; what the AI saves is quarantined at a lapse and erased at a cut (API Standard 7.4 rule 24) | A lease that ran out; a model or use revoked |
   | **controlled** (default) | Soft, then the controller is told to reach its minimal risk condition; when it reports it, or after `mrcSec`, the AI's power goes off | A signal, the AI-off control, a drill, a self-cut |
   | **hard** | AI power off now, within the budget (Section 4 rule 5) | Tamper, a failed self-test, a confinement trap (Section 9), or a signal asking for it on a profile where a hard cut is safe |

3. **A Warden MAY always do more than asked, never less,** with one exception that protects the world: a cut wider than one owner's devices, and any cut by a cut authority, MUST NOT be `hard`: the Warden MUST carry it out as `controlled` (HEART Command Center 1.0, Section 4.6). A soft cut may still become hard by the Warden's own rules (Sections 9, 10 and 12). The system's own `offline-ended` and `moving` cuts are `controlled` in the cut set, and the Warden may carry them out on the AI's power as `soft` (Section 12).
4. **What the AI already started** MUST be handled by the Core as for any brainless transition: pending Proposals and AI-initiated Actions are cancelled, a Trial from the brain is undone, and adopted Playbooks keep running (Core Standard 7.8).

---

## 8. Locked weights

1. **When required.** Locked weights are REQUIRED for KS-3, and for KS-2 whenever the weights are private: fine-tuned, licensed, or not publicly available. They are RECOMMENDED otherwise.
2. **How.** The weights MUST be stored encrypted. The key MUST live in the Warden's secure element. It MUST be released only under a valid lease, only into memory the AI compute cannot export (an inline decryption engine, or protected memory of a trusted execution environment), and it MUST be **erased from the AI compute at every cut and at power loss**. A cold start always needs a new lease.
3. **Bound to the machine.** The key MUST NOT leave the secure element in the clear, so a copied disk is useless on any other machine.
4. **The AI's own store is sealed by cut epoch and scratch epoch** (API Standard 7.4 rule 24). Where `card.brain.scratch` is `sealed`, the Warden MUST derive the **scratch key** from its own secret, its cut epoch, its **scratch epoch** and the SHA-256 of every model the lease names, and MUST release it only under a valid lease, as it does the weight key. At a lapse it MUST withdraw the key (quarantine). A cut, a drill included, raises the cut epoch. A lease with `fresh: true`, and a lapse longer than 1 hour on its own counter (or the shorter `brain.lapseEraseSec` its firmware holds for the profile), raise the scratch epoch, with no cut recorded and no cap spent. After a restart the Warden adds the time it was off to that lapse before the brain gets power: the first witnessed head it then verifies (in a lease, a cut or a renewal reply), less the trusted time it saved, less what its counter ran since the restart; a Warden with no trusted time erases the store at every restart. A raised epoch or a new model gives a key that cannot open the old store (cryptographic erase, NIST SP 800-88); otherwise the next valid lease under the same epochs releases it again. The AI's runtime, with every path it can write outside the store, is destroyed with the key at each erase (API Standard 7.4 rule 24). KS-2 and KS-3 use `none` or `sealed`.

---

## 9. Confinement: the AI cannot leave or reach around

1. **No network of its own.** The AI compute MUST have no network interface, radio or modem; everything it needs comes through the HEART Core, whose Valve and gate apply. Where the hardware allows it, the link between them SHOULD be one-way or filtered in hardware.
2. **No actuator path.** A bus, pin or interface MUST NOT connect the AI compute to the controller or the actuators. Its proposals reach the machine only as approved Actions through the Core.
3. **No reach into the HEART side.** Memory protection, separate chips or an IOMMU MUST stop the AI compute from reading the Warden's or the Core's keys and from writing anywhere on the HEART side.
4. **Traps cut.** An attempt to do any of these that the hardware can detect (a memory-protection fault on a protected region, a write to a blocked bus, a forbidden device opened) MUST make the Warden cut, hard, and record it.
5. **Nothing the machine does to its own switch can help it, with any tool, from anywhere, with any helper.** A machine that moves could turn its body, a tool, another machine or a misled person against its switch. HEART makes every such attempt useless:
    1. **The AI's mind is inside the exclusion region.** The AI compute, its memory and storage, the weight key, the power gate and the Warden MUST be sealed together in one **tamper-responding enclosure**: a case lined with a conductive mesh and sensors, potted where possible (as FIPS 140-3, Level 4). Drilling, cutting, prying, probing, heating, freezing or opening it MUST be detected **before** any conductor, the gate or the memory can be reached, and the response of Section 10 MUST follow at once: AI power off (hard), key erased, the AI's memory unpowered and its contents lost.
    2. **The only way in for power is the gate.** A connector, pin, test pad or cable MUST NOT carry power into the AI compute except through the Warden's gate inside the region, so a bypass needs a breach, which ends the AI first.
    3. **The attacker is switched off by its own first step.** The AI runs on the hardware it attacks: the first touch on the enclosure ends it, and its weights are unreadable without the erased key. A helper gains a machine with no AI, no key and a permanent tamper record.
    4. **Everything outside the region can only cut.** The AI-off controls, the cut-only antenna and their cables are outside it on purpose: pressing them cuts; breaking, unplugging or shielding them cuts or removes one of several paths. None can raise anything.
    5. **Silence is the last switch, and it needs nothing at the machine.** Only the pinned authorities can sign a lease, with the Warden's fresh nonce; block every cut path and the lease still runs out within the profile's cap.
    6. **Bringing the AI back needs people the AI cannot replace.** A tamper cut's Lift needs an inspection by the maker or an authorised service, the owner present, the Command Center's lift key and then a fresh lease, each step logged (Section 10 rule 5). A person misled into opening the machine ends its AI and cannot bring it back alone.
    7. **Keep-out zones as an extra layer.** The certified controller also keeps every part of the machine, and anything it holds, out of the region: an object whose size it cannot measure is treated as reaching as far as the machine's longest reach. Making, fitting or using a new tool is a `hazardous` change that needs a person. An attempt to move toward the region is refused and counts as a tripwire (Section 12).
    8. **Distance and hiding do not help.** Moving away from people, out of radio range, or behind a shield only brings silence. For KS-3, leaving the mission's area is a self-cut (Section 12).
    9. **No settings to move.** The Warden's pins MUST change only by a signed pin change with the owner's proof of presence (Section 3 rule 8; API Standard 7.4 rules 18, 16 and 8), and the caps only by new Warden firmware installed by a physical act (Section 3 rule 6).
6. **When required.** Rules 5.1 and 5.2 (the sealed region) are REQUIRED for KS-3 and for every KS-2 machine that can move or handle objects, and RECOMMENDED for other KS-2 machines.

---

## 10. Tamper: the weak link fails first

1. **Tamper is what the Warden senses itself, and nothing else:** its physical sensors (the enclosure opened, a seal broken, supply voltage or clock out of range or glitched, temperature out of range, probing of its secure element); and its own integrity checks (its store failing its check, `store`, Section 6.2 rule 3; its firmware not matching the published hash). A Core that stops signalling it is the watchdog cut (Section 12), not tamper. **Remote input never tampers:** the Warden MUST NOT record tamper for any remote input.
2. **Forgeries are counted, never tamper.** A forgery is a lease, cut or lift whose own signature (or `ownerSignature`, or its restore's root signature) does not verify under the pinned key it is checked against: its Command Center's lease or lift key, a cut authority's or owner's key a cut names, the owner key that made a cut, or the root. A forgery from any remote input MUST be refused and counted per source in the signed status, `forged: {lease, cut, lift, other}`, as totals that only go up, kept across restarts and power loss; the Warden keeps judging every later message as before (rate limits: API Standard 7.4 rule 15; the Command Center's response: HEART Command Center 1.0, Section 5). Everything else MUST be refused and counted as an **error** in the status (`errors`): a lease that fails a check of Section 5 (a nonce this Warden never issued, already used or too old; expired; for another system or under an old cut epoch); any certificate that fails (revoked, ended, for another job or scope, not in the log, or not signed by the root); a signature by a key the Warden has not pinned (for example the old Command Center's after a move); every rotation statement it refuses (Section 3 rule 9); and a model measurement no lease names (Section 5 rule 9). So no one on the network, no misconfigured host, no breached Command Center and no revocation of a Command Center's certificate can destroy a machine's AI.
3. **On any tamper event, the Warden MUST do these, in this order and before anything else:** the AI's power is cut (hard); the weight key and runtime key are erased from the AI compute and withdrawn; the event is written to the Warden's permanent record and to its status (`tamper`, never cleared), and kept in its cut set as the Warden's own cut.
4. The AI is then inoperable **before** an attacker could defeat the Warden itself: the weak link fails first (Section 17).
5. **Lifting a tamper cut** MUST need the machine to be inspected (the maker or an authorised service), its owner's proof of presence at the machine, and the Lift of Section 6.3; the Command Center logs each step.

---

## 11. The Warden's signed status

The Warden reports its state in a status ([`warden-status.schema.json`](schemas/1.0/warden-status.schema.json)) signed with its own key, typed: the bytes `"HEART-v1/warden-status"`, a zero byte, and the RFC 8785 JSON of the status (an untyped signature is refused), which the host relays and cannot change. Its fields include its class, the firmware hash its boot ROM measured (RATS, RFC 9334), its state (`on-lease`, `offline`, `cut` or `tampered`), the lease, what the AI may do now, the measured local model (`model`, Section 5 rule 9), its counter, a fresh nonce, its cut epoch and the number of cuts in force, the refused Proposals and rejected answers since the last status, the last cut (`lastCut`: counter time, `by`, the cut's ID as `signal` and, for a cut it observed itself, its kind as `why`) and its time to power off, the veto epoch of each cut in force that has one (`vetoEpochs`), its count of cuts from others in the last 24 hours, 30 days and 365 days (`caps`, Section 6.2 rule 8), its count of drills ended by their salt in the last 24 hours and 30 days (`drills: {day, month}`, Section 6.2 rule 8), the number of complete Lifts in their cooling-off (`held`, Section 6.3 rule 5), the cut epoch of the scratch key it has released (`scratch`) and its scratch epoch (`scratchEpoch`, Section 8 rule 4), the forgery counts of the 8 sources with the most, the last drill, and every tamper event. The last drill (`drill`) appears only after the drill's Lift; until then `lastCut` shows it as any other Command Center cut, `by: "command-center"` (API Standard 7.4 rule 9.7).

**The Warden signs only what it observed.** `lastCut.why` names only a reason the Warden saw itself: `ai-off`, `tamper`, `offline-ended` (its own counter), `self-cut` (its own watchdog, limits, confinement trap, fault or mission area), `memory-full` (its own store full) and `moving` (a re-pin whose presence it checked itself). A system's own cut that the host reports (`self-cut`, `moving`, `state-rollback` or `memory-full`) is recorded with `lastCut.by: "host"` and no `why`; the host's label travels unsigned beside the status as `hostWhy`, never evidence (HEART Command Center 1.0, Section 4.4 rule 7).

1. **The counter strictly increases** from one status to the next, across restarts and power loss. A Command Center MUST refuse a status whose counter is not higher than the last it saw, and treats a fall in the tamper record as tamper.
2. **Every status carries a fresh nonce**, and the next lease must carry it (Section 5 rule 3).
3. **The Core MUST send the latest status with every lease renewal** (HEART Command Center 1.0, Section 3). A system that sends no valid status gets no lease when it states class KS-1 to KS-3, and also when it ever stated KS-1 to KS-3 or ever showed a Warden: stating `KS-0` later does not undo that.
4. **`refused` and `rejected` are the Warden's counts**: the Proposals the gate refused and the answers rejected, as the Core reported them to the Warden; `forged` and `errors` are as in Section 10 rule 2. Tripwires read `refused` and `rejected` from here, never the host's own numbers. A rising `forged` count only raises an alert: the Command Center never cuts, holds leases or trips on it (HEART Command Center 1.0, Section 5).
5. **Tripwires, dashboards and drills use only Warden-signed status** and the Command Center's own observations, never what the host says about itself.
6. A Command Center MUST refuse to renew a lease for a Warden whose firmware hash is not a published one, or whose status does not verify.

---

## 12. The Warden's own cuts

The Warden MUST cut by itself, without any message, when:

1. the HEART Core has not signalled it within `watchdogSec` (its **watchdog**; this is never tamper);
2. the Core reports that the gate refused `limits.brainRefusalsPerHour` of the brain's Proposals within an hour, or that 3 answers were rejected (API Standard 7.4 rule 12);
3. a confinement trap fires (Section 9);
4. the narrowing of Section 5 rule 8 reaches no uses, or auto mode ends (Section 5 rule 10; API Standard 7.4 rule 19.3);
5. for KS-3, the machine leaves the area of its mission, or loses its position, where the mission says so.

Each such cut is `controlled`, except the trap, which is `hard`. Each is one of the Warden's own cuts, with an ID it makes itself: no lease clears it, and it is lifted as API Standard 7.4 rule 13 says for a cut by the system itself.

**The Core's own cuts reach the Warden first.** A self-cut, the end of auto mode and a move to another Command Center (API Standard 7.4 rules 12, 18 and 19) each get their ID from the Warden (never the host), go into its cut set and raise its cut epoch before the Core records them. The Core never holds a cut the Warden does not.

**The system's own cuts are `controlled`.** In the cut set, `self-cut`, `offline-ended`, `moving`, `state-rollback` and `memory-full` each have category `controlled` (API Standard 7.4 rule 9.6). For `offline-ended` and `moving` the Warden may cut the AI's power as `soft` (Section 7).

**Narrowing is never a full cut.** A `revoke-model` or `revoke-use`, from any source, removes that model or use only. It never becomes a `brain-off`.

---

## 13. Fire drills

1. **Real cuts, indistinguishable.** The Command Center MUST cut each KS-2 machine at least once a quarter and each KS-3 machine at least once a month, unannounced, at a random time inside the hour its owner chose or in a phase its profile names as harmless. A drill is an ordinary Command Center cut with a drill mark and the system's one Command Center category (API Standard 7.4 rule 9.7): the Warden, its status, its light and everything the brain can sense treat it as any other cut, before and after its Lift, held for the hour (Section 6.3 rule 5; HEART Command Center 1.0, Section 12 rule 7).
2. **Measured.** The Warden reports how long the power took to go off (`msToPowerOff`). A drill passes if the minimal risk condition was reached within `mrcSec` and power went off within budget.
3. **Consequences.** A machine that fails a drill, or cannot be drilled when one is due, MUST be capped at Autonomy Level A2 (Pulse `autonomy.limitedBy: brain-cut`) until it passes one.
4. **Published.** The results are published without device data (HEART Command Center 1.0, Section 12).
5. **People drill too.** The root's key holders sign a test certificate once a year (HEART Command Center 1.0, Section 4.2).

---

## 14. What the owner sees

1. **One light on the machine**, driven by the Warden, never by the AI:
   - **green** while the AI is powered under a lease, auto mode included;
   - **amber** while it is brainless for any other reason (a drill looks the same);
   - **red** after tamper, while any of the Warden's own cuts stands (Section 12, and the AI-off latch), and after a failed write of the power output or the store (Section 4 rule 4). Red flashes after tamper or a failed write.
2. **One AI-off control** on the machine, and one **Cut AI** button on the device's page and in the app (a cut by the owner's key), with **Stop: I think something is wrong** beside it for a safety cut. No code and no second person are needed to cut.
3. **Leases renew by themselves**; the owner never sees them unless one fails.
4. **Bringing their own device's AI back** follows [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md), Section 5 (Section 6.3 rules 5 and 6 here); after any other party's cut the page shows when the Lift acts, with a **Cut again** button (HEART Command Center 1.0, Section 4.4 rule 8).
5. **The last drill** is shown on the device's page, for example "Switch tested 12 days ago: AI off in 0.8 s".

---

## 15. Building one

1. **The software Warden.** The reference Core has a software Warden (`heart_core::warden`) and its daemon runs it (`[warden]`, with its inputs as local files and its heartbeat written to a power output). It keeps every rule of this document that software can keep, and releases the runtime key to the daemon's model loader (`[brain.local_model]`), which writes it to a file for the model runtime and removes it when the Warden withdraws it. Every test and simulator uses it.
2. **What the software Warden protects against.** It protects against a compromised **Command Center** (one that signs anything still cannot keep the AI powered past a cut, lift a cut it may not lift, or sign a lease in advance), not against a compromised **host**, on which it runs. A product that has only the software Warden MUST NOT claim KS-1 or above: KS-1 needs a Warden in a secure element or trusted execution environment, and KS-2 and KS-3 the hardware Warden of Sections 3 and 4. The reference daemon with `[warden]` reports class KS-1 by default so that the Command Center's Warden checks run in tests; a deployment with only the software Warden claims nothing above KS-0 by it, and MUST NOT state KS-2 or KS-3 outside tests. The software Warden's host drives its counter, its presence control and its sealed-store seed, so its signed status and `lastCut` are evidence only of what the host allowed (HEART Command Center 1.0, Section 4.4 rule 7).
3. **The reference Warden module** is an open board (secure microcontroller and secure element, heartbeat power switches, headers for an AI-off control and a cut-only receiver) that a maker adds instead of designing a Warden. It behaves exactly as the software Warden does.
4. **Proof.** The protocol is model-checked with TLA+ and TLC (`heart-core-rs/formal/`) over every order of events, with a host that sends any arguments, a Command Center that signs anything, a network that drops, delays and replays everything, several cuts at once, and dishonest witnesses (proved for the model, not the code). Checked: power only under an accepted lease, within its cap and nonce; no nonce powers it twice; **a cut sticks**, through any lease, restart, replay or delay, until its own Lift; every cut can be lifted by its rightful authority; no wide cut is lifted without a logged root-signed restore that kept its wait; tamper holds. Further models: `DeviceCap` (`DeviceCapped`, `OneUnloggedPerDevice`, `OwnerNeverCapped`, `OwnCutsNeverCapped`), `Rollout` (`ObeyedWithinStep`, `StepsSpaced`, `NoStepAfterHalt`, `UnloggedStepOne`, `OwnerUnstaged`), `LiftThreshold` (`MoreSignersToLift`, `CoolingHeld`, `EveryCutLiftable`, `OwnerOneStep`) and `Persistence` (`SameView`, `NoCarryOver`, `NewModelFresh`).
5. **Tests.** Part 9 lists the tests for a Warden: `P6-WARDEN-HEARTBEAT`, `P6-WARDEN-NONCE`, `P6-WARDEN-CLOCK`, `P6-WARDEN-MEMORY`, `P6-LEASE-FENCE`, `P6-CUT-ANY`, `P6-CUT-STICKS`, `P6-CUT-NOTIME`, `P6-LIFT-AUTHORITY`, `P6-LIFT-WIDE`, `P6-AI-OFF-CONTROL`, `P6-WARDEN-TAMPER`, `P6-WARDEN-ERRORS`, `P6-WARDEN-REMOTE`, `P6-WARDEN-ISSUED`, `P6-WARDEN-OWN-CUTS`, `P6-WARDEN-REVOKED`, `P6-STATE-ROLLBACK`, `P6-CUT-FACTS`, `P6-LIFT-REALTIME`, `P6-LIFT-OWNER`, `P6-WEIGHTS-LOCKED`, `P6-AI-CONFINED`, `P6-SWITCH-UNREACHABLE`, `P6-SAFE-CUT`, `P6-CUT-RECEIVER`, `P6-DRILL`, `P6-CAP-DEVICE`, `P6-UNLOGGED-ONE`, `P6-ROLLOUT`, `P6-LIFT-TWO-KEYS`, `P6-LIFT-COOLING`, `P6-KEY-JOBS`, `P6-DEADMAN`, `P6-DRILL-HIDDEN`, `P6-SCRATCH`, `P6-AI-OUTSIDE`, `P6-PROOF-FRESH`, `P6-REACH`, `P6-RELEASE-LOG`, `P6-SIGN-WHAT-YOU-SEE`, `P6-LAPSE-ERASE` and `P6-SAFETY-LIFT`.
6. **Only logged firmware.** A Warden installs a firmware image only with the inclusion of its `release` entry under a fresh witnessed head, checked with its own pinned witness keys, and only 24 hours after that head, or 1 hour after it for a release the root signs as urgent (HEART Command Center 1.0, Section 6.5). The physical act of Section 3 rule 6 is still needed.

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
