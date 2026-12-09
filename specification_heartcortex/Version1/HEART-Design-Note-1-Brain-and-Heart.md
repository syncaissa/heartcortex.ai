# HEART-CORTEX Design Note 1: The Brain and the Heart

**How a HEART uses an AI model safely, wherever the model runs**

**Author:** M. K. Patil
**Track:** Track 3 (Stop 3B): Sections 1 to 5. Section 6 is background.

> **Status:** HEART-CORTEX 1.0 Candidate. Informative: this document adds no requirements. The rules are in [Part 7, HEART Core](HEART-Core-Standard-1.0.md), Sections 7.1 to 7.7, and [Part 6](HEART-Part-6-Human-Control-and-Safety-1.0.md); this note explains why they are as they are. A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

---

## 1. The architecture

A HEART product has three layers:

| Layer | Trust | What it is |
|---|---|---|
| **Proposer** (the "brain") | Untrusted | An AI model or planner, anywhere. It may only propose. |
| **Monitor** (the "heart", HEART Core) | Trusted, small, testable | A reference monitor (Anderson, 1972): one check every proposal passes, which the proposer cannot bypass. It holds the rules, limits and undo. |
| **Actuation** (the product's controller) | Outside HEART | Runs the real-time loops and safety functions. The monitor changes supervisory settings only, through normal commands. |

This is the **simplex architecture** (Sha, 2001): a complex, unverified part beside a simple, trusted one that keeps the product in its normal behaviour when the complex part is removed. In one line: *the brain proposes, the heart decides.*

The proposer never sends a command. It sends a **Proposal**: what to change, the expected effect, and when to undo it. The monitor checks it against the facts, limits, guards and approval rules, then tries it in small watched steps, and undoes it if things get worse (Part 7, Sections 7.1 to 7.5).

"Send raw signals to a model, do what comes back" fails on safety (a wrong answer sets a dangerous value), offline use, speed (a motor stall needs milliseconds) and privacy. So the monitor checks every Proposal and physical changes need a person; rules (Playbooks) and the undo run on the device with no model; real-time protection stays in the controller; and only computed features leave, through the Valve (data-egress filter).

## 2. Where each job runs

Rules, checks and the undo run on the device. A model may run on the device, a Gateway, a phone or in the cloud; a local model on a Gateway uses the same formats as one in the cloud, and a fleet service that learns across devices is outside the standard. HEART never needs the cloud: when no model is in reach, the heart still keeps the system running. A kept fix can become a learned rule (a learned Playbook) once a person adopts it (Part 7, Section 7.6): the **Evolving** in HEART. Our hypothesis, not yet measured, is that this lets a product handle more of its known faults without a model over time.

## 3. Example: a temperature that overshoots

An air conditioner overshoots its target temperature by 12% for three cycles in hot weather. Its controller runs the real-time loop; the HEART may only change supervisory settings, such as the ramp rate of the target.

1. **Detect.** A threshold raises `performance.overshoot`.
2. **Rules first.** No Playbook covers it.
3. **Summarise.** The HEART sends a Consultation: "overshoot 12%, 3 cycles, ambient 31 °C, current ramp rate 2.0 °C per minute, allowed range 1.0 to 3.0, largest step 0.2". It sends no raw readings and nothing about the people in the room.
4. **Propose.** The model answers: "ramp rate 2.0 to 1.6 in two steps, 10 minutes apart. Expect overshoot below 5% within 3 cycles. Undo if overshoot goes above 15% or any new alert appears. Basis: on this model, a gentler ramp overshoots less in hot weather."
5. **Check.** The target exists, the value is in range, and the steps fit the envelope. The change is physical, so the HEART Hub asks the owner: "Ramp the temperature more gently: 2.0 to 1.6 °C per minute, in two steps, back to 2.0 if it gets worse. Approve?" One approval covers both steps and the undo.
6. **Try.** Ramp rate 1.8, wait 10 minutes, check. Ramp rate 1.6, check.
7. **Verify.** Overshoot is now 4%: the change is kept. Had it reached 15%, the HEART would have put back 2.0 by itself.
8. **Remember.** The HEART proposes a Playbook: "when overshoot reaches 5%, set the ramp rate to 1.6, between 1.6 and 2.0, at most 0.2 per step, with the same undo". The owner adopts it as physical. Next summer, if the ramp rate is back at 2.0, the device fixes this itself, in seconds, with no network.

## 4. Three design choices

1. **May a model change a value with no person?** Only a `write` on the owner's allowlist for `ai`, inside its envelope, at A5. **Never a physical change** (Part 6): that becomes automatic only as a Playbook a person adopted after approving it once.
2. **Is the fleet service standard?** No. The standard defines the formats (Consultation, Proposal, Outcome); a fleet's suggestion reaches each device as an ordinary Proposal, and sharing outcomes needs the owner's permission and passes the Valve.
3. **Are learned rules formal?** Yes. A learned Playbook records its origin, needs a person to adopt it, expires after a year unless renewed, and is suspended if its fix is undone twice in a row.

## 5. Other options

Rejected: raw signal streams to the cloud (privacy, cost, bandwidth), and a cloud that writes values directly (it bypasses the monitor). Compatible: a digital twin, where a model tests a fix on a simulated copy before it proposes (the Trial on the real device still runs), and federated learning across a fleet. Recommended: approval through HEART Hub, and, over a network, Proposals accepted only on a token with scope `heart.propose` issued to a model the owner registered (Part 4).

## 6. Sources *(informative)*

- J. P. Anderson, *Computer Security Technology Planning Study*, ESD-TR-73-51, 1972 (the reference monitor).
- L. Sha, "Using simplicity to control complexity", *IEEE Software* 18(4), 2001 (the simplex architecture).
- RFC 6241, NETCONF, Section 8.4 (confirmed commit, the model for the Trial).
