# The HEART-CORTEX kill switch in one page

**How anyone entitled can take an AI's brain away, how long it stays away, and how it comes back**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Track:** Track 1: all of it. Everyone who builds, owns or regulates an AI product should be able to read this page.

> **Status:** HEART-CORTEX 1.0 Candidate. Informative: this document adds no requirements. The rules are in [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md) and its annexes, [API Standard 7.4](HEART-API-Standard-1.0.md), [HEART Command Center 1.0](HEART-Command-Center-1.0.md) and [HEART Warden 1.0](HEART-Warden-1.0.md).

**HEART-CORTEX** is an open standard for apps, products and devices. **HEART** (Holistic Evolving AI for Reconnaissance & Tending) keeps a product healthy; **CORTEX** (Control and Oversight of Reasoning, Trust and EXecution) keeps people in control of its AI. This page shows one way people stay in control: the switch that takes the AI away.

**How mature it is.** The protocol is model-checked and proved for its model, not for the code; the software is built and tested; the hardware Warden is specified, not built; the second implementation was written by a separate AI agent, not by independent people; nothing has had an independent review yet; and the timing was measured in software on a virtual machine, not on hardware ([Kill Switch 1.0, Section 9](HEART-Kill-Switch-1.0.md)).

---

## Three objects, one rule

| | **Lease** | **Cut** | **Lift** |
|---|---|---|---|
| **Its job** | Gives permission to use the AI, for a short time | Takes the permission away | Removes one cut |
| **Who signs it** | The Command Center | Anyone entitled to cut: the owner, the Command Center, a cut authority, the device itself | The authority the table below names for that cut |
| **How it ends** | By itself, on the device's own clock (5 minutes by default) | By its own Lift. A cut by anyone but the owner or the device also fades after 24 hours, unless it is a cut authority's cut proved in the public log | |

**The rule:** the AI may run only while there is a valid **Lease** and no **Cut** is in force. **A Lease never removes a Cut.** Only a Lift does, and a Lift removes only the one cut it names.

```
               Lease (short, must answer the device's fresh question)
 Command Center ─────────────────────────────────────────────► Device ──► AI may run
                                                                 ▲
 Owner, Command Center,     Cut (has an ID; no clock can         │
 cut authority, the device ─ stop it) ───────────────────────────┤ ──► AI off when it arrives
                                                                 │
 The rightful authority ─── Lift (names one cut ID) ─────────────┘ ──► that cut is gone;
                                                                       the AI needs a Lease too
```

**How long a cut lasts.** The owner's cut, the device's own cuts and, on a device that trusts a root, a cut authority's cut proved in the witnessed public log stay until their own Lift. Every other cut (every Command Center cut, and a cut authority's cut outside the log) fades 24 hours after the device heard it, one per signer a month. To keep an AI away for longer, the Command Center simply gives no more leases.

---

## The flow, step by step

1. **Normal day.** The device keeps asking its Command Center for a lease. Each request carries a fresh random number and the device's cut count, and the lease must repeat both, so a lease cannot be signed in advance, replayed, copied to another machine, or used after a cut.
2. **Someone cuts.** Any one entitled party sends a Cut. The device checks the signature and that the signer may cut this device, and stops using the AI the moment the cut arrives, without looking at its clock. A cut that turns the whole AI off also ends the lease the device holds. A restart, a crash, a power cut or a replayed lease does not bring the AI back. A cut that waits at the Command Center reaches the device at its next lease request.
3. **Silence also cuts.** If the Command Center stops answering, or the network is blocked, the lease runs out on the device's own clock: within 5 minutes on a machine that moves or acts, and within at most an hour otherwise; in auto mode, after its offline time ([Kill Switch 1.0, Section 6](HEART-Kill-Switch-1.0.md)).
4. **The device keeps working.** Without its AI the device still does its job by its rules: the thermostat keeps the house warm, the robot parks. On a machine with a Warden, the machine first reaches its safe state, then the AI's power goes off. **The switch cuts the brain, never the machine.**
5. **The cut is lifted.** The rightful authority signs a Lift that names this cut. Lifting never brings the AI back by itself: a fresh lease is needed too.

---

## Who may lift which cut

| The cut | Lifted by | Wait |
|---|---|---|
| **Own**: the owner's ordinary cut | The owner alone (in person, on a machine that moves or acts) | None |
| **Safety**: the owner's "Stop: I think something is wrong" | The owner **and** a second person: another owner, or a person at the Command Center | 1 hour; 24 hours for the owner alone on a product with one owner |
| **Self and tamper**: the device's own cuts, the machine's AI-off button, tamper | The Command Center **and** the owner, present; at the end of auto mode or a move, the Command Center alone (with the owner on a machine) | 1 hour; none at the end of auto mode or a move |
| **External**: the Command Center, its alarms and drills, a cut authority | The Command Center **and** the owner (an alarm also after a written review; a drill by its secret); or that authority **and** the owner; with no root, a Command Center cut of more than one owner by 3 of its key holders after a published review; for a cut in the public log, 5 of 9 key holders, in public | 1 hour (an alarm: 1 hour after the cut, then 1 hour more; with no root, 3 key holders: 24 hours); 24 hours, or 72 for everything, once another authority confirmed it, and then only the 5 of 9 key holders lift it, counted from when their decision is public |

During every wait anyone can cut again. A cut made before the device moved to another Command Center is never lifted by the owner alone. The exact rows are in [Kill Switch 1.0, Section 5](HEART-Kill-Switch-1.0.md). **Cutting is easy. Lifting is deliberate.**

---

## Why it is hard to beat

The known attacks, and what stops each, are in the one threat table of [HEART Command Center 1.0, Section 11](HEART-Command-Center-1.0.md). The short version: a lease must answer the device's fresh question, so it cannot be replayed; a lease never removes a cut, and no clock can stop one; a saved cut survives restarts; a device takes at most 4 cuts from others a day and broad cuts spread in steps, which bounds misuse of the switch to silence many devices (the **Sannata Syndrome**: Silencing of All Neural Networks And Thinking Agents); a person signs exactly what their own app shows, and is asked only a few times; drills look exactly like real cuts, and everything the AI wrote is erased at a cut; and on a machine with a **Warden**, a separate chip holds the AI's power.

---

## What it cannot do

It cuts the **brain**. If a device's own core software is taken over and the device has no Warden, that software decides what runs, and no remote switch can stop it: that case is met by revoking the device's identity and by the machine's own physical stop, outside HEART. A machine that runs its AI on board and can move or act needs a hardware Warden for this reason. Even with a Warden, a hacked computer in front of it can drop a cut sent only to that computer, which is why cuts go through the Command Center or the Warden's own receiver. For devices without a Warden, the 2 % group cap relies on the Command Center's count of them. An owner fooled into lifting their own ordinary cut is not stopped, by design: that is why the owner can mark a cut as a safety cut. Only the Command Center, the owner or the root (many key holders together) can stop a whole fleet fast; anyone else is limited, so that the switch can never stop the world ([Kill Switch 1.0, Section 7](HEART-Kill-Switch-1.0.md)).

**Where the details are:** the requirements in [HEART Kill Switch 1.0](HEART-Kill-Switch-1.0.md); the tests in [Part 9](HEART-Part-9-Testing-and-Certification-1.0.md); the argument and evidence in the [Kill Switch Safety Case](HEART-Kill-Switch-Safety-Case-1.0.md).
