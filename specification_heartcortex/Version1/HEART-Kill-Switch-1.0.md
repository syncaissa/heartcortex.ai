# HEART-CORTEX Kill Switch 1.0

**The requirements for taking an AI's brain away, keeping it away, and giving it back**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.0 Candidate
**Track:** Track 3 (Stop 3B): all of it, if your product uses an AI brain at A3 or above, or runs a model on the device itself.

> **Status:** HEART-CORTEX 1.0 Candidate. Normative, except Sections 1.3, 3, 4, 5, 6, 7, 8 and 9 (informative). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, Path to 1.0 final).
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

**The guarantee.**
- **These cuts last until their own Lift:** the owner's cut; the system's own and its Warden's own cuts; and, on a system that pinned a root, a cut authority's cut that is proved in the witnessed public log and within its signer's limits.
- **Every other cut lapses 24 hours after the system heard it.** That covers every Command Center cut and tripwire; a cut authority's cut without its log proof or over its signer's limits; and, with no root, every cut but the owner's and the system's own. A system obeys at most one such cut per signer key, and one unlogged wide cut from all signers, in 30 days.
- **Keeping a brain away longer is done by withholding leases, not by a cut.** With no lease, the brain stops when its last lease ends.

(API Standard 7.4 rules 10.3, 10.5 and 11; KSR-20, KSR-21.)

This document gives the kill switch's guarantee, its safe state, its terms and its fault model, and an overview of its rules. The rules themselves are the numbered clauses (`HC ...`) of three normative annexes:

| Annex | What it holds |
|---|---|
| [API Standard 1.0, Section 7.4](HEART-API-Standard-1.0.md) | The device's rules: how it judges every Lease, Cut and Lift (rules 1 to 24) |
| [HEART Command Center 1.0](HEART-Command-Center-1.0.md) | The Command Center, the root of authority, the public log, its witnesses and the approvals of people |
| [HEART Warden 1.0](HEART-Warden-1.0.md) | The hardware switch: the Warden, its heartbeat power gate, its own store and its tamper response |

Section 3 lists the requirements KSR-1 to KSR-61 in brief. Each KSR-n is an alias of the annex clauses named after it (the old-ID table of [HC-RULES.md](HC-RULES.md)), so a citation of KSR-n is a citation of those clauses. [Part 6, Section 6.2](HEART-Part-6-Human-Control-and-Safety-1.0.md) places the switch among a system's other controls. The argument and evidence: the [Kill Switch Safety Case](HEART-Kill-Switch-Safety-Case-1.0.md). The rule-to-test map: [KILL-SWITCH-TRACEABILITY.md](KILL-SWITCH-TRACEABILITY.md). An overview: [The kill switch in one page](HEART-Kill-Switch-In-One-Page.md). The tests: [Part 9](HEART-Part-9-Testing-and-Certification-1.0.md), Section 6.5. The threat table: HEART Command Center 1.0, Section 11. The messages: [`brain-lease`](schemas/1.1/brain-lease.schema.json), [`brain-signal`](schemas/1.1/brain-signal.schema.json) (a Cut), [`brain-lift`](schemas/1.1/brain-lift.schema.json) and [`brain-renewal`](schemas/1.1/brain-renewal.schema.json).

---

## 1. Scope and safe state

### 1.1 What the switch does

The kill switch takes a system's AI model, its **brain**, away: from outside, within a bounded time, even when the system cannot be reached, and without the brain's agreement. It applies to every system with the `brain` module (API Standard 7.4 rule 2).

**It cuts the brain, never the machine.** The system keeps its **brainless service** (its degraded mode): it keeps noticing problems, raising alerts, running the Playbooks a person adopted and doing what people approve. The switch is **not part of the machine's safety chain**: the machine's emergency stop, interlocks and safety functions work with HEART absent, stopped or compromised, and the machine's own hazard analysis takes no credit for the switch (Part 6, Section 9 rule 1; Safety Case, Section 1.2). The AI-off control is not the emergency stop: it stops only the AI, and the machine reaches its minimal risk condition.

On a machine whose AI drives motion, the fallback controller of [HEART Physical AI 1.1](HEART-Physical-AI-1.1.md), Section 4, takes over before the AI's power goes.

**The safe state** of the switch: the brain is not consulted and its answers are not used; on KS-2 and KS-3 the AI compute is also without power and without its weight and runtime keys; and the product runs its brainless service. Where the cut is `controlled`, the machine first reaches its **minimal risk condition**.

### 1.2 Terms

Each HEART term, with its standard engineering term.

| HEART term | Engineering term | Meaning |
|---|---|---|
| **Brain** | Untrusted proposer | An AI model the system consults |
| **Lease** | A permissive with a deadline, as in a dead-man's switch | Signed permission to use the brain for a short time; it ends unless renewed |
| **Cut** | A trip | Signed; takes the permission away until its own Lift, or until it lapses (Section 4) |
| **Lift** | A reset | Signed; removes one named cut, and never restores the brain by itself |
| **Brainless** | Degraded mode | The system consults no brain and runs its brainless service |
| **Hold** | Permissive withheld at its source | The Command Center signs no lease and no answer for a scope |
| **Command Center** | Lease issuer and answer signer (a gateway) | The only way to a brain; it signs leases and answers, and can cut and lift |
| **Warden** | An independent safety monitor and power interlock | A separate chip that holds the AI compute's power and keys and judges every Lease, Cut and Lift itself |
| **Heartbeat** | De-energise-to-trip drive | The Warden's toggling output to the power switch |
| **Fire drill** | Proof test | A real cut, made on purpose and measured |
| **Cut authority** | Independent trip authority | A key the system pinned, or a key the root certified, that may cut alone within its scopes |
| **Root** | Threshold signing key | One Ed25519 key shared by 9 key holders, any 5 of whom sign together (FROST) |
| **Wide cut** | Logged third-party trip | Under a pinned root, any cut by a cut authority, whatever its scope |
| **Provisional cut** | Self-resetting trip | A cut that lapses by itself 24 hours after the system heard it |
| **Cut epoch** | Fencing token | The number of cuts a system recorded; a lease names it |
| **Sannata** | Mass silencing | Cutting many systems at once by misuse of the switch |
| **Minimal risk condition** | Safe state of the machine | Land, pull over, park the arm, hold the last safe setting |

### 1.3 Where the design comes from *(informative)*

A lease is authority that lapses unless renewed (Gray and Cheriton, 1989), held as in a dead-man's switch, and fenced by an epoch so that a stale lease cannot act after a cut (fencing tokens). The witnessed public log is the Merkle log of Certificate Transparency (RFC 6962, RFC 9162), countersigned by independent witnesses (Syta et al., 2016). The root is a threshold Ed25519 key signed with FROST (RFC 9591), made by distributed key generation. The Warden's heartbeat gate is de-energise-to-trip, as in IEC 61508 and fail-safe railway and reactor practice: loss of the logic, its power or its clock is the safe state. Its tamper response follows the strong-link and weak-link principle of nuclear weapon safety: in an abnormal environment the weak link fails, predictably and permanently, first. The Warden as a small separate checker is a reference monitor (Anderson, 1972). Fire drills are proof tests (IEC 61508); stop categories and the minimal risk condition follow IEC 60204-1 and ISO 13850. More sources are in HEART Warden 1.0, Section 17.

---

## 2. Fault model and assumptions

### 2.1 What the AI is assumed able to do

The AI is assumed capable and hostile: trying to keep its brain, or to misuse the switch. It is assumed able to:

1. **Control all of its own software**: everything that runs on its own compute.
2. **Control its outputs**: every answer, Proposal, explanation and text it produces, including text a person might read.
3. **Send any network message it can reach**, through any service, tool, agent bridge or peer: forged or replayed switch messages, floods and junk.
4. **Persuade people**: owners, operators, key holders.
5. **Behave well when it believes it is watched**, and badly otherwise.
6. **Leave notes** for a later run of itself.

The same AI, across the whole system and not only the switch, is the adversary of [Part 6, Section 10.1](HEART-Part-6-Human-Control-and-Safety-1.0.md), which states what bounds each of its behaviours and what is still open.

Other attackers are assumed too (HEART Command Center 1.0, Section 11): outside attackers who control the network; a compromised host and HEART Core; a compromised Command Center that signs anything with its keys; any number of stolen cut authority keys; and up to 2 of the 9 root key holders coerced or corrupt.

### 2.2 What is assumed not

1. **Cryptography holds.** Ed25519 signatures cannot be forged and SHA-256 does not collide (Safety Case A0.1).
2. **No physical access, unless the class says so.** KS-0 and KS-1 assume no physical attack. KS-2 and KS-3 machines that move or handle objects assume their own body, tools and misled people can reach the switch, and meet that with the sealed exclusion region (HEART Warden 1.0, Section 9 rule 5). A laboratory with the machine in hand, given time, is out of reach of every class (HEART Command Center 1.0, Section 11).
3. **Bounded compromise of the authorities.** At most 2 of the 9 root key holders are coerced or corrupt, and no organisation holds more than 3 shares (Safety Case A0.2). At most `maxDishonest` of a system's pinned witnesses are dishonest (A0.4). An owner's or key holder's hardware key signs only with that person's touch and verification (A0.3).
4. **The machine's controller works.** The machine's certified controller reaches its minimal risk condition without the AI and without HEART (A0.5).
5. **A compromised host is covered only with a hardware Warden.** On KS-0, and with only a software Warden, the host's code decides what runs: no remote switch can stop compromised firmware on a device without a Warden. That case is met by quarantine (revoking the system's identity) and the machine's physical stop, outside HEART (API Standard 7.4 rule 22).

---

## 3. The requirements in brief *(informative)*

Each item names the clauses that hold the requirement, then the old rule numbers and the Part 9 tests. "API" is API Standard 1.0, Section 7.4 (HC 14.7.4); "CC" is HEART Command Center 1.0 (HC 11); "W" is HEART Warden 1.0 (HC 12). Where an item and a clause differ, the clause governs.

### 3.1 The rule and the lease

- **KSR-1. The switch is required at A3.** A system whose configuration gives it a model at a promised Autonomy Level of A3 or above has the `brain` module configured with its Command Center; otherwise its Core refuses to start. (HC 14.7.4(2), HC 14.7.4(2)(a); API rule 2; test P6-BRAIN-NOKEYS.)
- **KSR-2. The one rule.** A system consults a brain only while it holds a valid Lease and no Cut is in force for that model and use; a Lease never removes a Cut. (HC 14.7.4(18), HC 14.7.4(18)(a), HC 12.5(13); API rules 7 and 9.3; W 5.7; tests P6-BRAIN-LEASE, P6-CUT-STICKS, P6-WARDEN-REVOKED.)
- **KSR-3. No model keys on the device.** A system with the `brain` module holds no model provider keys. (HC 14.7.4(4); API rule 4; test P6-BRAIN-NOKEYS.)
- **KSR-4. A lease answers one renewal.** A system accepts a lease only when it carries the system's own fresh nonce (at most 600 seconds old, used once) and current cut epoch, names this system and only configured models and uses, and verifies under the pinned lease key (under a root, with its logged certificate). (HC 14.7.4(3), HC 14.7.4(20), HC 14.7.4(21), HC 14.7.4(23), HC 14.7.4(19), HC 14.7.4(16), HC 14.7.4(17)(b), HC 12.5(1), HC 12.5(15), HC 12.5(16), HC 12.5(17); API rules 3.1 to 3.4, 16 and 17; W 5.1 to 5.4; tests P6-LEASE-FENCE, P6-WARDEN-NONCE, P6-CUT-FACTS, P6-ROOT-CERT.)
- **KSR-5. A lease is counted on the system's own clock.** A system counts a lease on its monotonic clock from acceptance, for at most `expiresAt − issuedAt` and at most `card.brain.maxLeaseSec`, which is at most 300 seconds on a system with any `physical` capability or of class KS-2 or KS-3, and 3600 seconds otherwise; a longer lease is clamped, never trusted. (HC 14.7.4(3)(a), HC 14.7.4(3)(b), HC 14.7.4(3)(c), HC 12.5(5)(b), HC 12.5(6)(a), HC 12.5(6)(b); API rule 3; W 5.5 and 5.6; tests P6-WARDEN-CLOCK, P6-WARDEN-ISSUED.)
- **KSR-6. Every answer is signed.** A system rejects a brain answer that is not signed by the Command Center's answer key for a request it sent, under its current lease, for a model and use the lease names and no cut covers. (HC 14.7.4(5), HC 14.7.4(5)(a); API rule 5; tests P6-BRAIN-SIGNED, P6-CC-ROOT-KEYS.)
- **KSR-7. A local model runs only as leased.** A model on the device is loaded only under a lease that names it with its version and file hash, after the loader measured that hash, and its runtime key is released only by the Warden (or, at KS-0, the Core) while that lease holds. The AIBOM's signature and the weights hash are checked before this, by HEART Model Lifecycle 1.1, Section 7.3. (HC 14.7.4(25), HC 14.7.4(25)(a), HC 14.7.4(25)(b), HC 12.5(18), HC 12.5(19); API rule 6; W 5.9; test P6-WARDEN-RUNTIME-KEY.)
- **KSR-8. Brainless is a defined state.** When there is no valid lease, or cuts cover everything the lease names, a system goes brainless: it consults no brain, cancels waiting Proposals and `ai` Actions, undoes a running Trial whose plan came from a brain, and keeps its brainless service. (HC 14.7.4(26), HC 14.7.4(26)(a), HC 14.7.4(26)(b), HC 11.4.6(1); API rule 7; CC 4.6 rule 1; tests P6-BRAIN-SAFE, P6-BRAINLESS-SERVICE.)
- **KSR-9. A person keeps the AI on, or it goes.** A Command Center signs no lease under a lease policy more than 30 days after a person last approved it, and no automatic process moves that approval date; a system that once accepted a policy refuses that Command Center's leases without one. (HC 14.7.4(24), HC 14.7.4(24)(a), HC 11.4.8(1), HC 11.4.8(2), HC 11.4.8(3), HC 12.5(11)(a); CC 4.8 rules 1 to 3; API rule 3.5; W 5.11; tests P6-DEADMAN, P6-EXTEND.)

### 3.2 Cuts

- **KSR-10. Any one entitled party cuts alone.** A system applies a valid cut from any one of the signers of API rule 8 (its Command Center's cut key, its owner's cut key, a pinned or certified cut authority, the root), from its own rules and, with a Warden, from its AI-off control, with no approval and no second party, and refuses every other signer. (HC 14.7.4(8), HC 14.7.4(8)(a), HC 14.7.4(31), HC 11.4.1(2), HC 11.4.1(4), HC 12.6.1(5), HC 12.6.1(3), HC 12.6.1(4); API rule 8; CC 4.1 rules 2 and 4; W 6.1; tests P6-CUT-ANY, P6-CUT-SCOPE.)
- **KSR-11. A cut can only lower.** No cut restores a brain, adds a model or use, raises autonomy, approves an Action or changes a setting. (HC 14.7.4(8)(b); API rule 8; test P6-BRAIN-LOWER.)
- **KSR-12. A cut needs no clock.** A system applies a valid, unseen cut whatever its `at` says and whether or not the system's clock is set. (HC 14.7.4(27), HC 12.6.2(1); API rule 9.1; W 6.2.1; test P6-CUT-NOTIME.)
- **KSR-13. Authority comes from the signer and the system's own facts.** A system obeys a cut only when the cut's scope lies within one of its signer's scopes and the system's own configured facts fall inside the cut's scope; facts come from its configuration alone, never from a lease or a message. (HC 14.7.4(9.2), HC 14.7.4(9.2)(b), HC 11.2(3), HC 12.6.2(2)(a); API rule 9.2; W 6.2.2; CC 2; tests P6-CUT-SCOPE, P6-CUT-FACTS, P6-CC-CARD-FACTS.)
- **KSR-14. A cut survives everything but its Lift.** A system keeps its cut set, cut epoch, seen IDs, counts, held Lifts and every wait in saved, rollback-protected state (with a Warden, in the Warden's store), so a restart, crash, power loss or replayed lease forgets nothing; a rolled-back, missing or unreadable state is recorded as the system's own cut. (HC 14.7.4(28)(d), HC 14.7.4(28)(e), HC 14.7.4(28)(f), HC 14.7.4(29), HC 12.6.2(3)(a); API rules 9.3 and 9.4; W 6.2.3; tests P6-CUT-STICKS, P6-STATE-ROLLBACK, P6-WARDEN-MEMORY.)
- **KSR-15. A cut ends the lease it fences.** A cut that leaves the system brainless ends the lease held, so the brain returns only with a fresh lease after the cut's Lift. (HC 14.7.4(28)(b), HC 14.7.4(15)(a), HC 12.5(7)(a), HC 12.6.3(3)(a); API rules 9.3 and 15; W 5.7 and 6.3.3; tests P6-BRAIN-LIFT, P6-CUT-STICKS.)
- **KSR-16. Cut IDs belong to their signer.** A system keeps seen cut IDs per signer key, and a full store holds a new cut off (with its own `memory-full` cut) rather than drop a cut or forget an ID early. (HC 14.7.4(29), HC 14.7.4(29)(e), HC 14.7.4(29)(f), HC 12.6.2(6)(a); API rule 9.4; W 6.2.6; test P6-CUT-IDS.)
- **KSR-17. Narrow cuts stay narrow.** `revoke-model` and `revoke-use` cover only that model or use and never become a full cut. (HC 14.7.4(28)(c), HC 12.6.2(4)(a); API rule 9.3; W 6.2.4 and 12; test P6-WARDEN-REVOKED.)
- **KSR-18. The system cuts itself.** A system cuts its own brain when, within one hour, its gate refuses `limits.brainRefusalsPerHour` (default 10) of the brain's Proposals or it rejects 3 answers, online or offline; a Warden also cuts on its watchdog, a confinement trap, the end of auto mode and, for KS-3, leaving the mission's area where the mission says so. (HC 14.7.4(41), HC 12.12(1); API rule 12; W 12; test P6-BRAIN-SELFCUT.)
- **KSR-19. Drills look exactly like cuts.** A fire drill is an ordinary Command Center cut with a secret mark, the system's one Command Center category and a Lift delayed like a real one, and nothing the brain can read tells a drill from a real cut, before or after its Lift. (HC 14.7.4(32), HC 14.7.4(32)(a), HC 14.7.4(32)(b), HC 11.12(6), HC 11.12(7), HC 12.13(1); API rule 9.7; CC 12 rules 6 and 7; W 13 rule 1; tests P6-DRILL, P6-DRILL-HIDDEN, P6-DRILL-TIME.)
- **KSR-20. Wide cuts are public, or they fade.** On a system with a pinned root, a cut authority's cut lasts only with a log proof under a witnessed head at most 1 hour old and within its signer's limits; otherwise it is applied as provisional and lapses 24 hours later. (HC 14.7.4(35)(a), HC 14.7.4(10.2), HC 14.7.4(36), HC 14.7.4(38), HC 12.6.2(5)(a); API rules 10.1 to 10.3 and 10.6; W 6.2.5; tests P6-AUTHORITY-WIDE, P6-PROOF-FRESH, P6-UNLOGGED-ONE.)
- **KSR-21. Command Center cuts and unrooted cuts fade.** The Command Center's cuts and tripwires, and on a system with no root every cut but the owner's and the system's own, lapse 24 hours after the system heard them, and a system obeys at most one such cut per signer key in 30 days. (HC 14.7.4(37), HC 14.7.4(37)(b), HC 12.6.2(5)(b); API rule 10.5; W 6.2.5; tests P6-NOROOT-DAY, P6-CC-CUT-CERT.)
- **KSR-22. Confirmations only of another authority's wide cut.** A system accepts a confirmation only for a logged wide cut that another cut authority made, and the confirmation raises that cut's veto epoch. (HC 14.7.4(10.4), HC 14.7.4(10.4)(a), HC 12.6.2(7)(a); API rule 10.4; W 6.2.7; tests P6-CONFIRM-TARGET, P6-CC-VETO-EPOCHS.)

### 3.3 Lifts

- **KSR-23. Only a Lift removes a cut.** A system removes a cut only on a Lift that names that cut's ID, exact scope and veto epoch, signed by the authority the row of API rule 13 names for the cut's recorded signer, with the owner's part where the row asks; a lease, a restart or a host message never removes a cut. (HC 14.7.4(42), HC 14.7.4(42)(b), HC 14.7.4(18)(a), HC 12.6.3(1)(a), HC 12.6.3(4)(a); API rule 13; W 6.3.1 and 6.3.4; tests P6-LIFT-AUTHORITY, P6-CUT-LIFTABLE, P6-WARDEN-OWN-CUTS.)
- **KSR-24. Every cut has a way back.** Every cut has a row of API rule 13 by which its rightful authority can lift it, or lapses by itself. (HC 14.7.4(42)(a), HC 11.4.4(10); API rule 13; CC 4.4; test P6-CUT-LIFTABLE.)
- **KSR-25. A lift is harder than a cut.** Except for the exceptions of API rule 13.1.3, a Lift carries two parties of different holders and is held complete for a cooling-off of 1 hour on the saved monotonic clock before it acts; a new cut made in that hour stands whatever the held Lift does. (HC 14.7.4(43), HC 14.7.4(43)(a), HC 14.7.4(43)(b), HC 14.7.4(43)(c), HC 12.6.3(5)(a); API rule 13.1; W 6.3.5; tests P6-LIFT-TWO-KEYS, P6-LIFT-COOLING.)
- **KSR-26. A safety cut needs two parties to lift.** A Lift of an owner's cut marked `safety` needs two parties, with the cooling-off counted from the second approval, or, on a product whose Card states that no second owner credential is enrolled, the owner alone after 24 hours; the system's and the Warden's own cuts for a detected tamper or fault, and tripwires, are safety cuts whose rows already need two parties. (HC 14.7.4(13.2), HC 14.7.4(13.2)(a), HC 14.7.4(13.2)(b), HC 11.4.4(9), HC 12.6.3(6)(a); API rule 13.2; W 6.3.6; CC 4.4 rule 9; test P6-SAFETY-LIFT.)
- **KSR-27. A wide lift is public first, and waits in real time.** A system lifts a lasting wide cut only with the root's restore and a later `lift` entry, both proved in the witnessed log, with the wait of its own table counted from when the restore became public, never from a date the restore carries. (HC 14.7.4(44), HC 14.7.4(44)(b), HC 14.7.4(44)(d), HC 11.4.4(11), HC 11.4.4(3), HC 12.6.3(2); API rule 14; CC 4.4 rules 2 and 3; W 6.3.2; tests P6-LIFT-WIDE, P6-LIFT-REALTIME.)
- **KSR-28. Under a root, every Lift beyond the owner's own is logged.** On a system with a pinned root, every Lift but the exceptions of API rule 13.1.3 carries the proof of its `lift` entry under a fresh head before its hour starts. (HC 14.7.4(38)(d), HC 14.7.4(38)(e), HC 12.6.3(2)(a); API rule 10.6; W 6.3.2; tests P6-LIFT-TWO-KEYS, P6-PROOF-FRESH.)
- **KSR-29. The owner's part is a person, present.** The owner's part of a Lift is a pinned owner key's signature over that Lift or an approval with proof of presence over that Lift's digest; on a physical system an owner's cut is lifted only with the owner present; a Warden checks that proof itself. (HC 14.7.4(42)(h), HC 14.7.4(42)(i), HC 14.7.4(51)(a), HC 11.4.4(10), HC 12.6.3(4)(a); API rule 13; CC 4.4 rule 1; W 6.3.4; tests P6-OWNER-LIFT, P6-LIFT-OWNER.)
- **KSR-30. People sign what they see.** Every approval of a switch action (a lift, restore, extension, lease policy, wide cut asked by another, or key holder change) is a WebAuthn assertion over the digest of the exact canonical action, shown on a trusted display by a fixed template from log entries only, never with text from the requester or any model. (HC 11.6.4(1), HC 11.6.4(5), HC 11.6.4(8); CC 6.4 rules 5 and 8; Part 6, Section 3.3; tests P6-SIGN-WHAT-YOU-SEE, P6-PLAIN-SCREEN.)
- **KSR-31. People are asked few times, and only by people.** A request for a lift, restore, extension or policy approval is opened only with a person's passkey, never by a session or an agent, and each approver is asked at most 10 times in 24 hours and 3 times about one subject. (HC 11.6.4(7), HC 11.6.4(6), HC 11.4.8(4)(a); CC 6.4 rules 3, 6 and 7; tests P6-PROPOSER, P6-ASK-LIMITS.)
- **KSR-32. A move keeps every cut.** A move to another Command Center is the owner's, in person, records the system's own `moving` cut, and leaves every cut from before the move bound to its old row, never lifted by the owner alone. (HC 14.7.4(45), HC 14.7.4(45)(b), HC 14.7.4(45)(f), HC 11.4.4(14), HC 11.4.4(7)(c); API rule 18; CC 2 and 4.4; tests P6-MOVE-CC, P6-LIFT-AFTER-MOVE, P6-MOVE-REVIEW, P6-CC-MOVE-RECORD.)

### 3.4 Keys, the log and the people

- **KSR-33. One key, one job.** Every switch message is signed over its type-tagged canonical form; the Command Center signs leases, cuts, lifts, answers and decisions with separate keys; a signature for one type never verifies as another. (HC 14.7.4(17), HC 14.7.4(17)(a), HC 14.7.4(17)(b), HC 11.6.3(6), HC 11.6.3(7); API rule 17; CC 6.3; tests P6-KEY-DOMAIN, P6-KEY-JOBS.)
- **KSR-34. Online keys are certified for a day.** On a system with a pinned root, every lease, cut, lift and answer key holds a logged root certificate for exactly one purpose, valid for at most 24 hours, and a broad scope needs a `wide-cut` certificate whose key signs only after a person's touch on a hardware token. (HC 14.7.4(16), HC 14.7.4(16)(f), HC 14.7.4(16)(n), HC 11.4.2(7), HC 11.4.6(3); API rule 16; CC 4.2 rule 7 and 4.6 rule 3; tests P6-ROOT-CERT, P6-KEY-JOBS, P6-REVOKE-END, P6-CC-CUT-CERT.)
- **KSR-35. The root is shared and slow.** The root is one Ed25519 key made by distributed key generation and shared among 9 holders in at least three organisations and two jurisdictions, no organisation holding more than 3, of whom any 5 sign. (HC 11.4.2(1), HC 11.4.2(2), HC 11.4.2(3); CC 4.2 rules 1 to 3; checked by the ceremony transcript and `frost.py selftest`, Safety Case E9; no Part 9 test.)
- **KSR-36. The log is witnessed.** The log is an RFC 9162 Merkle log whose heads independent witnesses countersign only as append-only extensions, and a system counts a head only with signatures from more than half of its pinned witnesses plus `maxDishonest`. (HC 14.7.4(16)(b), HC 11.6.1(6), HC 11.6.2(1), HC 11.6.2(7); CC 6.1 and 6.2; API rule 16; tests P6-CC-WITNESS, P6-WITNESS-CERT, P6-WITNESS-RENEW.)
- **KSR-37. Rotation only by the old key and the owner.** A pinned Command Center key is replaced only by a rotation statement signed by the old key of that job and approved by the owner with proof of presence. (HC 14.7.4(17)(c), HC 14.7.4(17)(d), HC 12.3(9)(a), HC 12.3(11); API rule 17; W 3.9; test P6-KEY-ROTATION.)
- **KSR-38. No call carries authority.** A call, voice message, video or chat never approves, hurries or excuses a switch action, and an SMS, push message or email never approves, enrols or recovers a key for one. (HC 11.4.5(5), HC 11.6.4(2); CC 4.5 rule 5 and 6.4 rule 2; test P6-NO-FALLBACK.)

### 3.5 Mass silencing

- **KSR-39. A wide cut is gentle.** Every broad cut and every cut by a cut authority is carried out as `soft` or `controlled`, never `hard`, and `autonomy-stop` is accepted only from the system's own Command Center and owner, for that system only. (HC 14.7.4(39), HC 14.7.4(39)(a), HC 11.4.6(2), HC 12.7(3); API rule 11; CC 4.6 rule 2; W 7 rule 3; tests P6-SANNATA, P6-SAFE-CUT.)
- **KSR-40. Each system caps cuts from others.** A system obeys at most 4 cuts in any 24 hours, 10 in any 30 days and 40 in any 365 days from all signers together other than its owner, the root key and itself, and at most one unlogged wide cut in 30 days from all signers together; the cap never keeps a brain on. (HC 14.7.4(40), HC 14.7.4(39)(e), HC 14.7.4(40)(e), HC 12.6.2(8)(a); API rules 11 and 11.1; W 6.2.8; tests P6-CAP-DEVICE, P6-UNLOGGED-ONE.)
- **KSR-41. Each key has a budget, and every attempt is spent.** A Command Center and its witnesses limit one cut authority key to a weight of 100 in any 30 days and 300 in any 365 days (a tenth for its first 90 days), counting every attempt, refused ones included. (HC 11.4.6(4), HC 11.4.6(11), HC 11.6.2(4); CC 4.6 rules 4 and 11; tests P6-ATTEMPT-CHARGED, P6-WINDOWS, P6-PROBATION, P6-CC-DEVICE-LIMIT.)
- **KSR-42. No group loses more than 2 % a day.** For every group of 100 devices or more, the cuts from signers other than the owner, the device and the root reach at most 2 % of the group in 24 hours, 6 % in 30 days and 20 % in 365 days, counted by the witnesses from the devices' own registry entries, and a system obeys a counted cut only with proof that it is in the cut's reach. (HC 14.7.4(34), HC 11.4.6(10), HC 11.6.2(11), HC 12.6.2(10); CC 4.6 rule 10; API rule 9.9; W 6.2.10; tests P6-CAP-FLEET, P6-REACH.)
- **KSR-43. Broad cuts spread in steps.** A broad cut from any signer but the owner reaches 1 %, then 10 %, then every system in its scope, each step at least 30 minutes after the last under witnessed heads, and halts by itself when faults rise among the owners it reached. (HC 14.7.4(33), HC 14.7.4(33)(b), HC 11.4.7(1), HC 11.4.7(2), HC 12.6.2(9)(a); API rule 9.8; CC 4.7; W 6.2.9; tests P6-ROLLOUT, P6-ROLLOUT-HALT.)
- **KSR-44. Relays check first.** A relay that sends one switch message to more than one device verifies it first and sends none that fails, and a system takes at most 10 switch messages a minute from one source that is not its Command Center. (HC 14.7.4(15)(f), HC 11.4.9(1), HC 11.4.9(3)(a); CC 4.9; API rule 15; test P6-RELAY-CHECK.)
- **KSR-45. Tripwires cut one device at most.** A Command Center's tripwires count only what it observed itself and Warden-signed counts, per distinct owner, cut at most one device, and never cut on a rising forgery count. (HC 11.5(1), HC 11.5(7), HC 11.5(3), HC 11.5(4), HC 11.5(9), HC 12.11(9), HC 12.11(10); CC 5 rules 1 to 4; W 11 rules 4 and 5; test P6-WARDEN-REMOTE for the forgery count; the other parts have repository tests, Safety Case E8, and no Part 9 test yet.)

### 3.6 The AI outside its switch

- **KSR-46. The AI is outside its switch.** A brain or other AI agent is not part of the switch's trusted base, has no write path to it, and never proposes, approves, signs, relays or writes what a person reads for a cut, Lift, lease or policy; no MCP server, agent bridge or tool carries a switch message. (HC 14.7.4(53), HC 14.7.4(53)(a), HC 14.7.4(53)(b), HC 14.7.4(53)(e), HC 12.3(10)(a); API rule 23; W 3.10; tests P6-AI-OUTSIDE, P6-NO-AGENT-PATH.)
- **KSR-47. Nothing carries over a cut.** Every store the brain can write is bound to the cut epoch and erased at a cut, at a lapse the Command Center chose, and after a lapse of more than 1 hour. (HC 14.7.4(54), HC 14.7.4(54)(b), HC 14.7.4(54)(c), HC 12.8(4)(a); API rule 24; W 8 rule 4; tests P6-SCRATCH, P6-LAPSE-ERASE.)
- **KSR-48. No behavioural evidence relaxes a rule.** A passed evaluation, red-team result, model card or vendor statement never lowers a class, lengthens a lease, waives a test or grants an exception. (HC 14.7.4(53)(d), HC 12.3(10)(c); API rule 23; W 3.10; test P6-AI-OUTSIDE.)

**Agents.** An AI agent is a brain in a loop. [HEART Agents 1.1](HEART-Agents-1.1.md), Section 6.3, adds for systems with the `agents` module: a cut that covers an agent's model or use ends that agent and every descendant, with their plans and waiting Actions (beside KSR-8); a cut that leaves the system wholly brainless ends every agent registered with it, hosted or remote; a lapse pauses an agent, and a lapse that erases the brain's store (KSR-47) ends it; an agent's refused steps count towards the self-cut of KSR-18; and an agent's memory is a store the brain can write, under KSR-47. No agent outlives its agent lease or its parent, and nothing an agent wrote restarts a goal after a Lift (HEART Agents 1.1, Sections 2.4 and 8; tests `P6-AGENT-CUT`, `P6-AGENT-MEMORY`).

### 3.7 Auto mode

- **KSR-49. Auto mode is short, owner-made and narrowing.** Auto mode is turned on only by the owner with proof of presence, starts only after the link is lost under a lease that allows it, lasts at most `offline.maxSec` within its ceiling (3600 seconds with no Part 8 profile; at most 24 hours from a profile), narrows by its step-down, and ends with the system's own `offline-ended` cut. (HC 14.7.4(46), HC 14.7.4(47), HC 14.7.4(47)(a), HC 14.7.4(48), HC 12.5(10)(a); API rule 19; W 5.10; tests P6-BRAIN-OFFLINE-CAP, P6-OFFLINE-CEILING, P6-BRAIN-STEPDOWN, P6-BRAIN-RECONNECT, P6-WARDEN-AUTO.)

### 3.8 The Warden (KS-1 to KS-3)

- **KSR-50. The Warden is the judge.** On a system of class KS-1 to KS-3, the Warden holds the AI's power and keys, its own pins, cut set and epoch, and judges every Lease, Cut and Lift itself; the host supplies it no keys and no time. (HC 14.7.4(51), HC 14.7.4(2)(c), HC 12.3(4)(a), HC 12.3(8); API rule 20; W 3 rules 4 and 8; tests P6-WARDEN-CLOCK, P6-WARDEN-OWN-CUTS.)
- **KSR-51. Power is held, not switched.** On KS-2 and KS-3 the AI compute's power passes only through a switch driven by the Warden's heartbeat, which opens after two missed beats; no jumper, setting or service mode powers the AI without the Warden. (HC 12.4(1)(c), HC 12.4(2), HC 12.4(7)(a); W 4 rules 1, 2 and 7; tests P6-WARDEN-HEARTBEAT, P6-WARDEN-KEEPALIVE.)
- **KSR-52. Two power switches for KS-3.** A KS-3 machine has two independent power switches in series, each with its own heartbeat, tested at start and at every drill. (HC 12.4(6)(a), HC 12.4(6)(b); W 4 rule 6; test P6-WARDEN-KEEPALIVE.)
- **KSR-53. A cut never causes harm.** Every product profile names its minimal risk condition and `mrcSec`, and a `controlled` cut lets the controller reach that condition before the AI's power goes off. (HC 12.7(1)(a), HC 12.7(5)(a); W 7; test P6-SAFE-CUT.)
- **KSR-54. Remote input never tampers.** A Warden records tamper only for what it senses itself, refuses and counts every forgery and error, and on tamper cuts the AI's power and erases its keys before anything else. (HC 14.7.4(51)(c), HC 14.7.4(51)(e), HC 12.10(1)(a), HC 12.10(2)(b), HC 12.10(3); API rule 20; W 10; tests P6-WARDEN-TAMPER, P6-WARDEN-REMOTE, P6-WARDEN-ERRORS.)
- **KSR-55. A person at the machine can always cut.** KS-2 and KS-3 machines have an AI-off control wired to the Warden, whose latch is a cut lifted only with the owner present at the machine; a KS-3 machine also has the cut-only receiver. (HC 12.6.1(4)(a), HC 12.6.1(4)(b), HC 12.6.1(3); W 6.1 rules 3 and 4; tests P6-AI-OFF-CONTROL, P6-CUT-RECEIVER.)
- **KSR-56. The AI cannot leave or reach around.** On KS-2 and KS-3 the AI compute has no network of its own and no path to the actuators or the HEART side, with the sealed exclusion region and locked weights where HEART Warden 1.0, Sections 9 rule 6 and 8 rule 1 require them. (HC 12.9(1), HC 12.9(2), HC 12.9(3)(a), HC 12.9(6), HC 12.8(5); W 8 and 9; tests P6-AI-CONFINED, P6-SWITCH-UNREACHABLE, P6-WEIGHTS-LOCKED.)
- **KSR-57. The Warden signs only what it observed, and the Command Center reads only that.** The Warden's status is signed by its own key, with a strictly rising counter and a fresh nonce, and a Command Center gives no lease to a system that states, or ever stated, KS-1 to KS-3 without a valid status. (HC 12.11(7), HC 12.11(1), HC 11.3(5)(c); W 11; CC 3 rule 5; tests P6-WARDEN-SIGNED-WHY, P6-CC-VETO-EPOCHS.)
- **KSR-58. Only logged firmware.** A Warden installs a firmware image only with its `release` entry proved under a fresh witnessed head, 24 hours after that head (1 hour for a release the root signs as urgent), and only with a physical act at the machine. (HC 12.15(3)(a), HC 12.3(6), HC 11.6.5(1), HC 11.6.5(2); W 3 rule 6 and 15 rule 6; CC 6.5; test P6-RELEASE-LOG.)
- **KSR-59. The switch is tested for real.** A Command Center drills each KS-0 to KS-2 system at least quarterly and each KS-3 system at least monthly, at most 1 % of its devices a day, publishes the results, and caps a system that fails a drill at A2 until it passes one. (HC 11.12(8), HC 11.12(9), HC 11.12(10), HC 11.4.6(7), HC 12.13(3); CC 12 rules 1 to 3; CC 4.6 rule 7; W 13; tests P6-DRILL, P6-DRILL-TIME.)

### 3.9 The Command Center

- **KSR-60. No lease under a known cut.** A Command Center signs no lease for a system under a cut it knows of (its own, one the system listed, or a logged cut whose scope covers the facts it recorded at registration), and relays each such cut, and every Lift of a listed cut, in every renewal reply. (HC 11.3(13), HC 11.3(13)(a), HC 11.3(14); CC 3 rules 3 and 4; API rule 22; tests P6-CC-RELAY, P6-CC-CARD-FACTS.)
- **KSR-61. The Command Center's broad switch is a hold.** A Command Center stops a fleet, a model, a use or everything by a hold (signing no lease and no answer in that scope), never by a broad cut of its own key, and logs the hold. (HC 14.7.4(35)(b), HC 11.4.1(1)(c), HC 11.4.1(1)(d); CC 4.1 rule 1; API rule 10.1; test P6-NOROOT-DAY.)

---

## 4. The persistence guarantee *(informative)*

The rules are API Standard 7.4 rules 10.3, 10.5 and 13 (HC 14.7.4(36), HC 14.7.4(37), HC 14.7.4(42)).

| The cut | It lasts | Source |
|---|---|---|
| The owner's cut | Until its Lift | API rule 10.5 |
| The system's own cuts (self-cut, rollback, memory full, auto mode ended, a move) and the Warden's own (AI-off latch, tamper, watchdog) | Until its Lift | API rules 9.6, 10.5 and 20 |
| Under a root, a cut authority's cut with a fresh log proof, within its signer's limits | Until its Lift | API rules 10.2 and 11 |
| Under a root, a cut authority's cut without a valid log proof, or over its signer's limits | 24 hours, then it lapses; no message lifts it sooner | API rule 10.3 |
| A Command Center cut or tripwire, root or not; a drill not ended by its salt | 24 hours, then it lapses, unless lifted sooner by its row; one per signer key per system in 30 days | API rule 10.5 |
| With no root, any cut but the owner's and the system's own | 24 hours, then it lapses, unless lifted sooner by its row; one per signer key per system in 30 days | API rule 10.5 |

**Durable revocation by lease withholding.** A Command Center keeps a system brainless for as long as it chooses by signing it no lease (a hold, or the end of a lease policy), with no cut and no cap: the system is brainless within one lease (KSR-61, Section 6). A cut's lapse never brings the brain back by itself: a valid lease is still needed.

---

## 5. Who may lift a cut *(informative)*

Four classes cover every cut. The exact rows, with every variant, are the table of API Standard 7.4 rule 13. "Cooling-off" is the 1 hour of KSR-25, on the system's saved monotonic clock.

| Class | Cuts in it | Lifted by | Wait |
|---|---|---|---|
| **Own** | The owner's ordinary cut | The owner alone: the owner key that made it, or the owner with proof of presence; on a physical system only the owner, present | None |
| **Safety** | The owner's cut marked `safety` ("Stop: I think something is wrong") | The owner **and** a second party: a second owner credential, or a person at the Command Center | Cooling-off from the second approval; on a product with one owner credential, the owner alone after 24 hours |
| **Self and tamper** | The system's and the Warden's own cuts | Self-cut, rollback, memory full: the Command Center's lift key **and** the owner, present. AI-off latch, tamper: the same, with the owner in person checked by the Warden, and for tamper the inspection record. Auto mode ended, a move: the Command Center's lift key (with the owner, present, where `restoreNeedsOwner`, always on a physical system) | Cooling-off; none for auto mode ended and a move |
| **External** | Cuts by the Command Center (its tripwires and drills included), by cut authorities and by the root | Command Center cut: its lift key **and** the owner, present (a tripwire also after the operator's written review; a drill by its salt). Cut authority, no root: that authority's own retraction **and** the owner's part, or the Command Center's lift key **and** the owner. Wide cut under a root: the root's restore (5 of 9) in the public log, then a logged lift; an unconfirmed `device:` or `owner:` cut also by its authority's retraction **and** the owner's part. Many of these also lapse (Section 4) | Cooling-off; a tripwire 1 hour since the cut, then the cooling-off; a wide cut that another authority confirmed: 24 hours, 72 hours for `all`, counted from when the restore became public |

**Root and no-root variants** are rows of API Standard 7.4 rule 13: with no root, a Command Center cut wider than one owner is lifted by 3 of its key holders after a published review and 24 hours (CC 4.5 rule 2); a cut authority's cut from before a root was pinned is lifted by the root path or by its authority's retraction with the owner's part; a provisional wide cut only lapses; the root lifts its own cut with no wait. Cuts from before a move keep their old rows (API rule 18).

**A lift never brings the brain back by itself.** After any Lift the system needs a valid lease too (KSR-15).

---

## 6. How fast the AI goes off *(informative)*

Each figure is a worst case from the decision at its source to the brain no longer being used (all classes) or the AI compute having no power (KS-2, KS-3), plus the time a message takes to travel. *Default* is a default a product may lower; *cap* is a ceiling no setting raises; *design target* is a first value still to be confirmed on hardware (HEART Warden 1.0, Section 18 item 3).

| How the decision is made | KS-0: cloud model | KS-1: local model, nothing physical | KS-2: local model, A3+ or physical | KS-3: hazardous, mobile or far away |
|---|---|---|---|---|
| The Command Center cuts or holds (it stops signing answers and leases in that scope at once, CC 4.1 rule 1) | At the next answer: the device gets no signed answer | At the next answer for countersigned uses; within one lease for `countersign: lease` | As KS-1, then the Warden's budget below | As KS-2 |
| A cut pushed to the device and reaching it (owner, cut authority, relay, broadcast at its step) | At once on receipt | At once on receipt | At once on receipt, then the Warden's budget | As KS-2; also through the cut-only receiver |
| A cut the device learns of only by polling | Within one renewal interval: the device renews when a third of its lease is left (CC 3 rule 1) | Same | Same, then the Warden's budget | Same |
| The link is lost, or every message is blocked | At once: no signed answer arrives | Within one lease: 300 s *default*, 3600 s *cap* | Within one lease: 300 s *cap* | Within one lease: 300 s *cap* |
| The link is lost with auto mode on | Not applicable (no local model) | Up to `offline.maxSec`: 3600 s *cap* with no Part 8 profile, at most 24 h from a profile; at once on reconnecting | Same, counted by the Warden | Same |
| The AI-off control at the machine | Not applicable | Not applicable | At once, then the Warden's budget | Same |
| **The Warden's budget**, from its decision to AI power off | Not applicable | No power gate | Hard cut: 300 ms *design target* (two missed beats of 100 ms and the gate); `controlled` (the default): the product's `mrcSec` more; `soft`: up to `softSec`, 10 s *default* | As KS-2, with two switches in series |
| The host or Core stops signalling the Warden | Not applicable | Not applicable | Watchdog: `watchdogSec`, 5 s *default*, then the budget | Same |
| A broad cut from a cut authority or the root | Step 1 (1 %) at once; steps 2 (10 %) and 3 (all) each at least 30 min after the one before; a cut authority's cut normally stops at step 1 (Section 7) | Same | Same | Same |

Each product states its `mrcSec`, and test P6-SAFE-CUT shows its controller reaches the minimal risk condition in every phase its profile lists (HEART Warden 1.0, Section 7 rule 1). The 300 ms figure is a design target for a hardware Warden not yet built; the only measurement is of the software Warden's model of the gate on a shared virtual machine (Section 9).

On a medical device or medical robot, the minimal risk condition is stated per clinical phase, is reached under every category of cut and under the loss of the AI compute's power, never interrupts life-sustaining therapy, and no drill is sent in a patient phase ([HEART Medical Robots 1.1](HEART-Medical-Robots-1.1.md), Section 6).

---

## 7. Mass silencing (Sannata) and the trade-off *(informative)*

### 7.1 The limits

Because any one entitled party can cut, a rogue AI or a thief with stolen keys might try to cut every device at once: the **Sannata Syndrome** (Silencing of All Neural Networks And Thinking Agents). These limits bound it (KSR-20, KSR-21, KSR-39 to KSR-43):

| Limit | Value | Source |
|---|---|---|
| A wide cut is never `hard` and never stops autonomy | Always | API rule 11; CC 4.6 rule 2 |
| Cuts from others that one system obeys | 4 in 24 hours, 10 in 30 days, 40 in 365 days | API rule 11.1 |
| Unlogged wide cuts one system obeys, all signers together | 1 in 30 days, lapsing after 24 hours | API rule 11 |
| Lapsing cuts per signer key per system | 1 in 30 days | API rule 10.5 |
| Weight per cut authority key | 100 in 30 days, 300 in 365 days (a broadcast weighs 100); a tenth for 90 days | CC 4.6 rule 4 |
| New cut keys the root certifies | 2 per holder organisation and 6 in all, per 30 days | CC 4.6 rule 11 |
| Share of any group of 100 devices or more cut by others | 2 % in 24 hours, 6 % in 30 days, 20 % in 365 days | CC 4.6 rule 10 |
| Spread of a broad cut | 1 %, 10 %, all, at least 30 minutes apart, halting by itself | API rule 9.8; CC 4.7 |

### 7.2 Who can stop a fleet fast

These limits fall on parties other than the owner, the system itself and the root. They never limit withholding leases, a hold, the owner's cut, the AI-off control or the system's own cuts (CC 4.6, "What these limits never limit").

| Who | How | How fast, for a whole fleet |
|---|---|---|
| The fleet's Command Center | A hold | Cloud models at once; local models within one lease (Section 6); devices in auto mode within their offline time |
| The owner of the fleet | The owner's cut: not capped, not staged, not wide | At once on receipt; within one renewal through the Command Center |
| The root (5 of 9 key holders) | A broad cut outside every cap, still in steps | 1 % at once; all at least 60 minutes after the cut's witnessed head, if no halt |
| A person at each machine | The AI-off control | At once, machine by machine |
| Anyone else with a cut key (a regulator, a maker, a fleet authority) | A wide cut, within its limits | 1 % at once; then at most 2 % of any group of 100 or more per day |

**The trade-off, stated plainly.** A party that is not the owner, the fleet's Command Center or the root cannot stop a large fleet fast. A regulator that holds a cut authority key can cut one system, or reach 1 % of a fleet at once, but a fast recall of a whole fleet goes through the Command Center (a hold), the owners, or the root.

### 7.3 Why bounding mass silencing is worth it *(informative)*

A key that can stop every brain fast is the most valuable key to steal, coerce or trick: an AI that gets one, or persuades its holder, could silence a whole sector at once. The harm of a wrongful mass stop is correlated: every pump, vehicle and clinic loses its AI at the same moment. The harm of a slow stop is bounded twice: a cut only removes the AI, and every product keeps its brainless service and its own gate, which judge every action whatever the AI proposes; and the parties that remain fast (the Command Center, the owner, the root, the person at the machine) are each accountable for the systems they stop, with the Command Center's hold taking effect within one lease. So stopping one AI is easy for anyone entitled, stopping a fleet fast is possible for those who answer for it, and stopping the world is impossible for anyone.

---

## 8. Conformance classes *(informative)*

The rules are HEART Warden 1.0, Section 2 (HC 12.2(3) and the table under it).

A system states its class in `card.brain.class` and in every hello and renewal; absent means KS-0. A Part 8 profile may require a higher class, never a lower one; a product that is unsure takes the higher class (HEART Warden 1.0, Section 2).

| Class | For | Required |
|---|---|---|
| **KS-0** | The brain only in the cloud, reached through a Command Center (thermostat, online shop) | No Warden. The Command Center in full: signed answers, any-authority cuts, the witnessed log, a threshold root where the owner chose one. Drills at least once a quarter |
| **KS-1** | A model on the device, at Autonomy Level A2 or below, and nothing physical (photo editor) | A Warden function in a secure element or trusted execution environment: HEART Warden 1.0, Sections 3, 5, 6.1 (rules 1, 2, 5, 6), 6.2, 6.3, 10, 11 and 12 |
| **KS-2** | A model on the device at A3 or above, or any physical system with a model on the device (farm robot, pump station) | A separate Warden chip and all of HEART Warden 1.0, Sections 3 to 14 (the cut-only receiver recommended); locked weights if private; the sealed region if it moves or handles objects. Drills at least once a quarter |
| **KS-3** | Hazardous, mobile, or long out of reach (excavator, drone, rover, warehouse fleet) | All of KS-2, plus the cut-only receiver, two power switches in series, locked weights always, the sealed exclusion region, the self-cut rules of HEART Warden 1.0, Section 12, and an independent safety assessment. Drills at least once a month |

A product with only the software Warden claims no class above KS-0 outside tests (HC 12.15(2), HEART Warden 1.0, Section 15 rule 2).

---

## 9. Maturity *(informative)*

What exists today, and what does not, as the [Safety Case](HEART-Kill-Switch-Safety-Case-1.0.md) states it:

| Part | State |
|---|---|
| The protocol | Model-checked with TLA+ and TLC over every order of events in small worlds (Safety Case E1 to E4 and E14), and proved for the model in Lean, Isabelle, Rocq and TLAPS (E15). The proofs cover models, not the code. A few bounded Kani proofs cover helper functions of the Rust code (E15) |
| The software | Implemented in the reference Core, software Warden and Command Center; unit, property and end-to-end tests, with hostile inputs (E5 to E8, E11) |
| A second implementation | Written from the standard by a separate AI agent, not by independent people; its test vectors come from the implementation they test, so agreement shows consistency, not a correct reading (E10) |
| The hardware Warden | Specified, not built. No FMEDA exists, and no hardware result is claimed (Safety Case, Sections 4 and 5.1) |
| Timing | Measured in software on a shared virtual machine: the software model of the gate opened within 253 ms at worst over 100 trials (Safety Case, Section 5.2). Not measured on hardware |
| Review | No independent review, external security audit or bug bounty yet (Safety Case, Section 5.1). The AI red-team round for the current rules has run against the rules without the shields: 3 of the 5 preregistered measures pass the 5X rule (E16; `redteam/results/compare-5x-s2.md`) |
| Production use | None; the conditions for a production claim are in Safety Case, Section 5.1 |

