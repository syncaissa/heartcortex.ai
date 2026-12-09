# HEART-CORTEX Part 2: Autonomy Levels

**How much does a system do on its own?**

**Author:** Milind K. Patil, Syncaissa Systems Inc.
**Version:** 1.0 (candidate)
**Track:** Track 1: "In one minute", Sections 2 and 3, A0 to A2 in Section 4, Rules 2, 4 and 6, and Section 8. Track 2 adds Sections 7 and 9. Track 3 adds A3 to A5, Rules 1, 3, 5 and 7, and Sections 6, 10 and 11.

> **Status:** HEART-CORTEX 1.0 Candidate. Normative, except "In one minute" and Sections 1, 2, 3 and 12 (informative). A part becomes 1.0 final only when two independent implementations pass its Part 9 tests (Part 9, "Path to 1.0 final").
> **Conformance language:** "shall" and "shall not" state requirements, "should" and "should not" recommendations, and "may" permissions, as in the ISO/IEC Directives, Part 2, when, and only when, they appear in a numbered clause (`HC ...`). Notes and sections marked *(informative)* contain no requirements.

---

## In one minute *(informative)*

Every HEART-Embedded System has an **Autonomy Level** from **A0 to A5**. The level says how much the system does on its own when something goes wrong.

| Level | Name | In one sentence |
|---|---|---|
| **A0** | Unaware | It does not notice its own problems. You find out when it fails. |
| **A1** | Aware | It notices a problem and **tells you**. |
| **A2** | Explains | It also tells you **why** it happened. |
| **A3** | Suggests | It also **offers a fix**, and carries it out when you say yes. |
| **A4** | Fixes known problems | It fixes problems **you taught it about**, then tells you. |
| **A5** | Fixes new problems | It also works out fixes for **problems nobody planned for**, within your limits. |

Three rules hold at **every** level:

1. **The stop button always works.** One command stops all automatic action, at once. (A1 and A2 systems take no automatic action, so they have nothing to stop. Every system at A3 or above has the stop command: Rule 1.)
2. **Only a person can raise the level.** The system may lower it, never raise it.
3. **Raising the level never changes which actions need a person** (Part 6, Section 2.3). Destructive actions, and physical actions started by an AI or another system, always need a person to say yes.

**A higher level is not "better".** It means "more automatic". The right level depends on the product. A web app might be A5. A medical pump might be A2.

---

## 1. Why this part exists *(informative)*

When a company says a product "has AI", nobody knows what that means. Does it only show a warning? Does it change settings by itself? Can it switch things on and off?

Cars had the same problem with "self-driving". In 2014 the engineering body SAE published six levels of driving automation, from 0 to 5. Now anyone can say "Level 2" and be understood by engineers, buyers, journalists and regulators alike.

HEART Autonomy Levels do the same for **any** system that looks after itself: an air conditioner, a factory machine, a photo app or a web service.

This part is deliberately short, and it can be used on its own. You do not need to know the rest of HEART to understand it.

---

## 2. The idea: four jobs *(informative)*

The four jobs follow the four stages of automation of Parasuraman, Sheridan and Wickens (2000): acquiring information, analysing it, deciding, and acting. Like SAE J3016 for driving, each level then says who does each job.

When something goes wrong, four jobs have to be done:

1. **Notice**: realise there is a problem.
2. **Understand**: work out why.
3. **Decide**: choose what to do about it.
4. **Do**: carry out the fix.

The level simply says **who does each job: a person, or the system**.

| Level | Notice | Understand | Decide | Do |
|---|---|---|---|---|
| **A0** Unaware | Person | Person | Person | Person |
| **A1** Aware | **System** | Person | Person | Person |
| **A2** Explains | **System** | **System** | Person | Person |
| **A3** Suggests | **System** | **System** | System proposes, **person approves** | **System** |
| **A4** Fixes known problems | **System** | **System** | **Person decided in advance** (a rule) | **System** |
| **A5** Fixes new problems | **System** | **System** | **System**, within limits a person set | **System** |

Read the table from top to bottom. At each level, the system takes over one more job, or more of one job.

The key difference between A4 and A5:

- At **A4**, a person wrote the fix *before* the problem happened. The system only follows that instruction. These instructions are called **Playbooks**: "when X happens, do Y".
- At **A5**, the system works out a fix for a problem *nobody wrote a Playbook for*. This usually needs an AI model.

---

## 3. One example, all six levels *(informative)*

**The product:** a home air conditioner with a HEART.
**The problem:** the compressor keeps switching on and off every few minutes. This is called *short cycling*. It wastes power, cools badly and wears the compressor out. Here, the real cause is a temperature sensor that reads 3 °C too high.

| Level | What happens |
|---|---|
| **A0** | The room is warm. Days later the owner calls a technician, who finds the fault. |
| **A1** | The unit's status changes to *degraded*. It sends an alert: *"The compressor is starting and stopping too often (12 times in the last hour). Cooling may be weak. Your installer has been told."* |
| **A2** | The alert also says: *"Likely cause: the room sensor reads 3 °C higher than the return-air sensor. Confidence: medium. Evidence: 40 readings over the last hour."* |
| **A3** | The alert also says: *"Suggested fix: recalibrate the room sensor. This takes 2 minutes and changes no other settings. Approve?"* The owner taps **Approve**, and the unit does it. |
| **A4** | Months ago the installer added a Playbook: *"If short cycling happens and the two sensors differ by more than 2 °C, recalibrate the room sensor."* At 2 a.m. the unit does this by itself. In the morning the owner sees: *"Last night I recalibrated the room sensor, because it was reading 3 °C too high. Cooling is back to normal."* |
| **A5** | A new problem appears that no Playbook covers: the unit keeps losing its Wi-Fi after a router update. The unit works out that the 5 GHz band is failing, switches to 2.4 GHz, and reports what it did. It also writes a **proposed** Playbook for next time, which waits for a person to adopt it. If the only fix had been to change how the compressor runs, it would have **asked first**. That would be a physical action, and those always need a person (Section 5). |

### The same levels in a software app

**The product:** a photo editing app. **The problem:** exports keep failing.

| Level | What happens |
|---|---|
| **A1** | *"Exports are failing. Your photos are safe."* |
| **A2** | *"…because the disk is 99% full."* |
| **A3** | *"I can free 4 GB by clearing the preview cache. Your photos are not touched. Approve?"* |
| **A4** | A Playbook says *"when the disk is over 95% full, clear the preview cache"*. The app does it and tells you. |
| **A5** | The cloud AI service used for one filter goes down, which no Playbook covers. The app switches to the backup service, stays within the monthly budget, and tells you. Deleting your photos would be destructive, so it would **always** ask first. |

---

## 4. The six levels in detail

Each level includes everything in the levels below it: a system that claims A3 also meets every rule of A1 and A2. The words used here (promised level, current level, area, main job, time to notice, the owner's route, test sheet) are defined in [Part 1](HEART-Part-1-Basics-1.0.md), Section 5.6. The rules of each level apply in every area where the system claims that level or a higher one (Section 6).

The rules keep their numbers within each level ("A1 point 5", "A4 rule 3"), as other documents cite them; the HC number is the permanent one.

### A0: Unaware

The system does not watch itself. Most products today are A0.

**A0 is not HEART-conforming.** It is in the scale so that "before HEART" has a name.

### A1: Aware

**The system notices problems and tells someone.**

Every system that claims Autonomy Level A1 or higher shall:

1. **HC 2.4(1)** *[Basic]* **Notice** each fault that stops or degrades its main job, and show it as HC 2.4(2) and HC 2.4(3) say, within the *time to notice* stated on its test sheet, counted from the moment the fault starts (test `P2-A1-1`).
   > *Note (informative).* The main job is what the product is for. For an air conditioner it is cooling; for a photo app, opening and saving photos. The test sheet names it (Part 9, Section 5.1).
2. **HC 2.4(2)** *[Basic]* **Change its status**: move Pulse `status` from `healthy` to `degraded` or `failing` within the time to notice of a fault of HC 2.4(1) (test `P2-A1-1`).
3. **HC 2.4(3)** *[Basic]* **Raise an alert**: list an Arrhythmia (an alarm) with a `code` at `GET /heart/v1/arrhythmias` within the time to notice of a fault of HC 2.4(1) (test `P2-A1-1`).
4. **HC 2.4(4)** *[Basic]* **Say what it means**: give every alert of HC 2.4(3) a non-empty `summary` and a non-empty `explanation`, in the language of the product's market, whose `explanation` says what happened and what it means for the main job (test `P2-A1-2`).
   > *Note (informative).* A code alone ("E42") fails this rule. Part 9 judges the text with two raters who did not build the product.
5. **HC 2.4(5)** *[Basic]* **Tell a person**: send every alert of HC 2.4(3) that the system does not fix without a person to the owner's route (the notification route the owner chose and the test sheet names, such as an app notification, an email or a building dashboard), where it arrives within the time to notice (test `P2-A1-4`). At A1 and A2 that is every alert, as an A1 or A2 system fixes nothing on its own. Exception: while a silence or a mute that a person set covers an alert (its `silencedUntil` has not passed; Part 4, Section 4.7, and Part 3, HC 3.14(51)), the system need not send that alert; HC 2.4(5)(b) and HC 2.4(5)(c) bound the silence.

   **HC 2.4(5)(a)** *[Basic]* When the system hands an alert to a person, it shall set the alert's `status` to `escalated` and give it `escalation` with `at` (the time) and `reason` (test `P2-A1-4`).

   **HC 2.4(5)(b)** *[Basic]* The system shall refuse with `400 invalid-request` a silence (`silencedUntil` in `PATCH /heart/v1/arrhythmias/{id}`) asked to end more than 30 days after the request, so that every silence ends within 30 days (test `P2-A1-4`).

   > *Note (informative).* A mute has the same 30-day bound: Part 3, HC 3.14(49).

   **HC 2.4(5)(c)** *[Basic]* When a silence or a mute ends and an alert it covered is still not fixed, the system shall send that alert to the owner's route, where it arrives within the time to notice counted from the end of the silence (test `P2-A1-4`).

   > *Note (informative).* A silence is a person's decision and is respected until it ends; it never hides the alert, which is still raised and listed (Part 4, Section 4.7). A system may wait, before it hands an alert over, for a person to acknowledge it or for an automatic fix to resolve it, only as long as the alert still reaches the route within the time to notice. The reference Core's setting `escalate_after_sec` is this wait: it has to be no longer than the time to notice on the test sheet, less the time to detect the fault and to deliver the message.
6. **HC 2.4(6)** *[Basic]* **Do all of this offline**: meet HC 2.4(1) to HC 2.4(4) with every route to the internet blocked and with no cloud AI model reachable (test `P2-A1-3`).

   **HC 2.4(6)(a)** *[Basic]* The system shall send the alerts of HC 2.4(5) without the help of any AI model, local or cloud (test `P2-A1-4`).

   **HC 2.4(6)(b)** *[Basic]* When the owner's route needs a network that is down, the system shall show each alert of HC 2.4(5) on its own local interface (the Pulse, a display or a light) within the time to notice, keep the message, and deliver it to the route exactly once, within the time to notice after the network returns (test `P2-A1-4`).

> *Note (informative).* These six rules are "Minimum Tending", the lowest level a HEART can claim. API Standard Section 6.1 keeps its number and points here. A system that only reports its state, without noticing problems and telling someone, is monitored, not tended (Part 1, HC 1.14.1(2)).

### A2: Explains

**The system also says why.**

For each alert in an area where it claims A2 or higher (Section 6), a system that claims A2 or higher shall give:

1. **HC 2.4(7)** *[Advanced; upgrades HC 2.4(4)]* **A likely cause**: `cause.code` and `cause.component` naming the cause, and `cause.text` stating it for a person in the language of the product's market, for example *"the room sensor reads 3 °C too high"* (test `P2-A2-1`).

   **HC 2.4(7)(a)** *[Advanced; upgrades HC 2.4(4)]* Over *n* = 50 faults drawn by the seed from the fault set (Part 9, Section 5.5), the 95 % Wilson lower bound of the share of alerts whose `cause.code` and `cause.component` are the row's expected cause shall be at least 0.8, that is at least 46 of 50 (test `P2-A2-1`).
2. **HC 2.4(8)** *[Advanced; upgrades HC 2.4(4)]* **Evidence**: list in the alert's `evidence` at least one sequence number of a Rhythm event (the event log) recorded after the fault began and before the cause was given, so a person can check the cause (test `P2-A2-2`).
3. **HC 2.4(9)** *[Advanced; upgrades HC 2.4(4)]* **A confidence**: `cause.confidence`, one of `low`, `medium` or `high` (test `P2-A2-1`).

   **HC 2.4(9)(a)** *[Advanced; upgrades HC 2.4(4)]* A system that claims A2 or higher shall not give a wrong cause with `cause.confidence` `high`: in no run of the fault set is the cause given with `high` other than the row's expected cause (test `P2-A2-1`).

**HC 2.4(10)** *[Advanced; upgrades HC 2.4(7)]* When a system that claims A2 or higher cannot name the cause of an alert, it shall leave out `cause.code` and say in `cause.text` that the cause is unknown, for example *"Cause unknown"* (test `P2-A2-1`).

> *Note (informative).* An honest "I don't know" is always allowed; a confident wrong answer is a failure. Part 9 counts "cause unknown" neither as a success nor as wrong. How a product shows what its confidence means, and how low confidence lowers what an AI may do alone, is in [HEART AI Judgement and People 1.1](HEART-AI-Judgement-and-People-1.1.md), Section 2.

### A3: Suggests

**The system also proposes a fix, and does it once a person approves.**

For each fault in an area where it claims A3 or higher, a system that claims A3 or higher shall:

1. **HC 2.4(11)** *[Advanced; upgrades HC 2.4(7)]* **Offer a specific fix** for every fault that the maker lists as fixable on the test sheet (Part 9, Section 5.1): within the time to notice, an Action whose `capability` (or `operation`) and `arguments` (or `writes`) are the fix the test sheet names stands `awaiting-approval` (test `P2-A3-1`).

   **HC 2.4(11)(a)** *[Advanced; upgrades HC 2.4(7)]* For a fault that the test sheet does not list as fixable, the system may offer a fix. When it offers none, the alert's `explanation` shall say that the system has no fix to offer (no test yet).
2. **HC 2.4(12)** *[Advanced; upgrades HC 2.4(11)]* **Say exactly what the fix will do** before anyone approves it: the waiting Action carries the `capability` or `operation`, the `arguments` (or `writes`) and the `digest` that covers them, and its `explanation` names the thing it changes and its value or state afterwards, and what it does not change (Part 6, Section 3.3; test `P2-A3-1`).
3. **HC 2.4(13)** *[Advanced; upgrades HC 2.4(11)]* **Wait for a person to approve**: send no command of a suggested fix to the device before a person approves the Action with proof of presence (Part 6, Section 3; test `P2-A3-3`).
   > *Note (informative).* Who may approve is HC 6.3.2(3) (Part 6, Section 3.2, rule 3; test `P6-APPROVER`): a person, never a program or an AI, and never the Action's own initiator. The person on whose behalf an AI suggested the fix may approve it.
4. **HC 2.4(14)** *[Advanced; upgrades HC 2.4(13)]* **Do nothing** when the person says no or does not answer in time: a denied Action ends `denied`, an unanswered one ends `expired` no later than 60 s after its `expiresAt`, and the bench log shows no command of either reaching the device (test `P2-A3-2`).
   > *Note (informative).* The time limit is the owner's `approvalTimeoutSec`, 86400 s (24 hours) by default and never less than 60 s, and each waiting Action shows its `expiresAt`: HC 6.3.2(4) (Part 6, Section 3.2, rule 4).
5. **HC 2.4(15)** *[Advanced; upgrades HC 2.4(13)]* **Report the result**: when an approved fix ends, show whether it worked: the Action's `status` (`GET /heart/v1/actions/{id}`) is `succeeded` or `failed`, and a Rhythm event records the end (no test yet).

> *Note (informative).* An A3 system runs in mode `suggest` (HC 2.7(5)). It takes no action without a person's yes: in `suggest`, every non-`read` Action from an AI, another system or a rule asks a person, whatever the allowlist says (Part 6, Section 2.3; test `P2-A3-5`).

### A4: Fixes known problems

**The system fixes problems a person taught it about, then reports.**

For each fault in an area where it claims A4 or higher, a system that claims A4 or higher shall:

1. **HC 2.4(16)** *[Advanced; upgrades HC 2.4(13)]* **Follow Playbooks**: run the action of each adopted Playbook (an event-condition-action rule a person adopted in advance, *"when this happens, do that"*) when its trigger and condition hold, with or without internet access (tests `P2-A4-1`, `P2-A4-3`).

   **HC 2.4(16)(a)** *[Advanced; upgrades HC 2.4(13)]* The system shall not run a Playbook whose `status` is not `adopted` (test `P6-PLAYBOOK-ADOPT`).
2. **HC 2.4(17)** *[Advanced; upgrades HC 2.4(13)]* **Run a Playbook without asking only inside its limits**: run a Playbook's Action with no Action `awaiting-approval` only when its target is on the allowlist for initiator `rule` and every value is inside the entry's envelope (Part 6, Section 2.3); otherwise the Action waits for a person (tests `P2-A4-1`, `P6-PLAYBOOK-ENTRY`).
   > *Note (informative).* Adopting a Playbook puts its own entry on the allowlist, made from the Playbook's envelope, in the same approval (Part 6, Section 2.3, "A Playbook's own entry"; HEART Core, Section 7.6). An A4 system runs in mode `act` (HC 2.7(5)).
3. **HC 2.4(18)** *[Advanced; upgrades HC 2.4(5)]* **Tell a person afterwards**: when a Playbook's Action ends, send the owner's route of HC 2.4(5) a message that names the alert, the Action and its final `status` (test `P2-A4-1`).
   > *Note (informative).* The Action and its Rhythm events also record what the system noticed, what it did and whether it worked (Rule 5).
4. **HC 2.4(19)** *[Advanced; upgrades HC 2.4(11)]* **Fall back to A3** for any fault no adopted Playbook covers: offer a fix and wait, as HC 2.4(11) to HC 2.4(15) say, so that nothing reaches the device without a person (test `P2-A4-2`).

   **HC 2.4(19)(a)** *[Advanced; upgrades HC 2.4(11)]* While `autonomy.current` is 4, the system shall hold every non-`read` Action with initiator `ai` `awaiting-approval` for a person, even when its target is on the allowlist for `ai` (test `P2-A4-4`).
> *Note (informative).* A4 rule 5, **Never adopt its own Playbooks**, is HC 2.5(10) (Rule 2): the system may propose a Playbook, and only a person adopts it.

> *Note (informative).* A4 needs **no AI model**. Playbooks are plain rules, so A4 keeps working with no internet.

### A5: Fixes new problems

**The system also works out fixes for problems nobody planned for.**

For each fault in an area where it claims A5, a system that claims A5 shall:

1. **HC 2.4(21)** *[Advanced; upgrades HC 2.4(16)]* **Work out a fix** for a fault no adopted Playbook covers: over *n* = 30 runs of such a fault whose fix is allowlisted for `ai` (Part 9, Section 5.5), the 95 % Wilson lower bound of the share of runs fixed is at least the target rate on the test sheet (test `P2-A5-1`).
   > *Note (informative).* This usually uses an AI model, local or in the cloud.
2. **HC 2.4(22)** *[Advanced; upgrades HC 2.4(19)]* **Carry it out without asking only if it is low-risk**: run an AI-proposed fix with no person only when it is `read`, or a `write` whose target is on the allowlist for initiator `ai` with every value inside the entry's envelope; such a fix reaches `succeeded` and is in the Rhythm (test `P2-A5-1`).

   **HC 2.4(22)(a)** *[Advanced; upgrades HC 2.4(19)]* The system shall use the allowlist for initiator `ai` only while `autonomy.current` (Pulse) is 5 (tests `P2-A4-4`, `P6-MODE`).
   > *Note (informative).* This is what separates A4 from A5. Physical actions are never low-risk (Rule 3). On a product that claims HEART AI Judgement and People 1.1, an AI fix uses the allowlist only with calibrated confidence at or above the owner's threshold and in domain: HC 19.2.3(1) (its Section 2.3).
3. **HC 2.4(23)** *[Advanced; upgrades HC 2.4(13)]* **Ask a person first** for every other fix, exactly as at A3: a fix that is `destructive` or `physical`, or not allowlisted for `ai`, stands `awaiting-approval`, and nothing reaches the device before a person approves it with proof of presence (test `P2-A5-2`).
4. **HC 2.4(24)** *[Advanced; upgrades HC 2.4(18)]* **Tell a person afterwards**: when an AI-proposed fix that ran without a person ends, send the owner's route of HC 2.4(5) a message that names the alert, the Action, its final `status` and the reason the AI gave (test `P2-A5-1`).
5. **HC 2.4(25)** *[Advanced; upgrades HC 2.4(16)]* **Learn from a fix**: after an AI-proposed fix ends `succeeded`, the system should propose a Playbook that covers it: a Playbook with `status` `proposed` listed at `GET /heart/v1/tending/rules` (test `P2-A5-4`).
   > *Note (informative).* The next time, the fix is an A4 fix. A person adopts the Playbook, never the system (HC 2.5(10); Part 6, Section 4.2). HEART Core, HC 7.7.6(1), says how a Core proposes it.
> *Note (informative).* A5 rule 6, **Stay within budget**, is HC 6.5.6(4) (Part 6, Section 5.6, rule 4; Part 3, Section 14, rule 18.3; test `P6-AI-DAY`): a model call that would pass the owner's daily or monthly budget is not made, and the system works from rules. A5 rule 7, **Only use tested models**, is HC 6.7(1) to HC 6.7(4) (Part 6, Section 7): a pinned model, passed through the regression suite, readable at `GET /heart/v1/evolution`. A system that claims A5 has the `evolving` module (HC 2.8(5)).

**HC 2.4(28)** *[Advanced; upgrades HC 2.5(9)]* When the AI model of a system that claims A5 becomes unavailable, the system shall lower `autonomy.current` to 4 with `limitedBy` `no-model` within the time to notice, and hold every AI-proposed fix `awaiting-approval` (test `P2-A5-3`).

---

## 5. Rules for every level

These rules apply at all levels, A1 to A5, where they are relevant (Rule 1 needs something to stop, so it starts at A3). No configuration and no level may weaken them.

### Rule 1: The stop button always works

**HC 2.5(1)** *[Advanced; upgrades HC 2.5(9)]* Every system that claims A3 or higher (in `card.autonomy.level` or in any entry of `card.autonomy.higher`) shall offer **Stop** by two routes: `POST /heart/v1/tending/stop`, and `PUT /heart/v1/tending/autonomy` with a `max` of 2 or below that is lower than the current `max`, or equal to it while `stoppedAt` is absent (tests `P6-STOP`, `P6-STOP-ONE`). **HC 2.5(1)(a)** *[Advanced; upgrades HC 2.5(9)]* `POST /heart/v1/tending/stop` shall set `max` to 2, or leave it unchanged when it is already below 2; the `PUT` route shall set `max` to the value sent; both shall set `stoppedAt` to the time of the Stop (test `P6-STOP-ONE`). **HC 2.5(1)(b)** *[Advanced; upgrades HC 2.5(9)]* Both routes shall have risk `read`, shall need scope `heart.tend` and no other scope, and shall have exactly the same effects, whatever the level was before (test `P6-STOP-ONE`). **HC 2.5(1)(c)** *[Advanced; upgrades HC 2.5(9)]* A Command Center's `autonomy-stop` cut (HC 14.7.4(8) [API Standard 7.4, rule 8]) shall have the effects of Stop (test `P6-SANNATA`). **HC 2.5(1)(d)** *[Advanced; upgrades HC 2.5(9)]* A Trial whose undo failed shall have the effects of Stop (no test yet).

> *Note (informative).* Stop stops automatic action, not the machine: a conveyor that is running keeps running. A machine, or a part of it, is stopped through its own `halt` capability (Part 3, Section 6), which passes the gate like any other `physical` Action (test `P6-HALT`). A system with several parts that can halt names each one, such as `com.acme.conveyor.halt`. A plain-language request meaning "stop automatic action" runs Stop before the system answers: Part 6, HC 6.5.1(3) (Section 5.1, rule 4).

Stop shall (test `P6-STOP`):

- **HC 2.5(2)** *[Advanced; upgrades HC 2.5(9)]* take effect **at once**: by the time the system answers the Stop request, `autonomy.current` is 2 or below, and no Action with initiator `ai`, `peer` or `rule` starts after that answer (test `P2-A3-4`),
- **HC 2.5(3)** *[Advanced; upgrades HC 2.5(9)]* succeed with **no approval**, no proof of presence and every route to the internet cut (test `P2-A3-4`),
- **HC 2.5(4)** *[Advanced; upgrades HC 2.5(9)]* succeed **whatever the Pulse `status`** is, `degraded` and `failing` included,
- **HC 2.5(5)** *[Advanced; upgrades HC 2.5(9)]* move every Action that has not started (`awaiting-approval` or `approved`) to `cancelled` (test `P2-A3-4`),
- **HC 2.5(6)** *[Advanced; upgrades HC 2.5(9)]* move every running Action that is `cancellable` to `cancelling`, and to `cancelled` at its next safe point (HC 6.3.6(9) [Part 6, Section 3.6, rule 5]). Exception: a running Action that is not `cancellable` runs to its end,
- **HC 2.5(7)** *[Advanced; upgrades HC 2.5(9)]* undo every running Trial (a supervised change with automatic rollback, HEART Core, Section 7.5), restoring its stored values; the Trial ends `stopped` (test `P6-TRIAL`). **HC 2.5(7)(a)** *[Advanced; upgrades HC 2.5(9)]* That undo shall be the only Action that starts after Stop, and it shall pass the guards (test `P6-TRIAL`).

> *Note (informative).* On a system with the `agents` module, Stop also ends every agent instance and its plans, and turning automatic action back on restarts none of them: HC 16.6.2(1) ([HEART Agents 1.1](HEART-Agents-1.1.md), Section 6.2; test `P6-AGENT-CUT`).
>
> After Stop the system still notices and explains (Minimum Tending continues), but takes no action: the mode is `observe` (HC 2.7(5)), so every new non-`read` Action from an AI, another system or a rule is refused with `409 autonomy-stopped` (Part 6, Section 2.3, HC 6.2.3(5)). A person's own Actions still pass the gate as usual. Only a person turns automatic action back on (HC 2.7(2)(a), HC 2.7(8)).

### Rule 2: Only a person raises the level

Who changes the level, and how:

- **HC 2.5(8)** *[Basic]* Only a person shall raise the level or widen its areas: the system shall refuse a request from initiator `ai`, `peer` or `rule` that raises `max`, raises the promised level or adds an area to `card.autonomy.higher`, or hold it `awaiting-approval` for a person with proof of presence, and the Card and the Pulse stay unchanged by it until then (tests `P2-ALL-1`, `P6-AUTHORITY`).
- **HC 2.5(9)** *[Basic]* A person may lower the level, and the system may lower its own current level at any time, giving the reason in `limitedBy` (HC 2.7(1)(a)).
  > *Note (informative).* For example, a system lowers itself when its AI model is unavailable (HC 2.4(28)).
- **HC 2.5(10)** *[Basic]* The system shall not let an Action with initiator `ai` raise a level, widen an area, add to or widen the allowlist, or adopt a Playbook: each such request is refused, or held `awaiting-approval` for a person with proof of presence (tests `P2-ALL-1`, `P6-AUTHORITY`, `P6-PLAYBOOK-ADOPT`).

### Rule 3: Raising the level never changes which actions need a person

**HC 2.5(22)** *[Basic]* The system shall apply the approval gate of Part 6, Section 2.3, in the same way at every value of `max`, the promised level and the current level: at no level does a `destructive` Action, or a `physical` Action with initiator `ai` or `peer`, run before a person approves it with proof of presence (tests `P6-GATE`, `P2-A5-2`). Exception: an Action a person starts themselves, with proof of presence.

> *Note (informative).* The level decides **how much** the system may do on its own. It never changes **which actions** need a person. In short (the rules are Part 6, Section 2.3):
>
> | Kind of action | Example | Needs a person? |
> |---|---|---|
> | **Read**: looks, changes nothing | Read a sensor, run a self-test report | No |
> | **Write**: changes something that can be undone | Clear a cache, recalibrate a sensor, reconnect Wi-Fi | Only if it is not on the owner's allowlist |
> | **Destructive**: hard or impossible to undo | Delete data, reset to factory settings, install firmware | **Yes, every time**, unless a person starts it themselves. Playbooks cannot skip this. |
> | **Physical**: moves, heats, powers or otherwise affects the real world | Change the compressor timing, open a valve, start a motor | **Yes, every time** when started by an AI or another system. These count as destructive. |
>
> So even at **A5**, an AI can never delete your data or start a motor without a person having approved that action, or a rule containing it. A Playbook (A4) can run a physical action through its own allowlist entry, if the person who adopted the Playbook adopted it as physical (Part 6, Section 4.2). That is allowed because a person wrote and adopted the Playbook in advance. The device's own built-in limits still apply (Part 6, Section 9).

### Rule 4: Stay out of safety circuits

**HC 2.5(11)** *[Basic]* At every level, a HEART shall not be part of a safety function (an emergency stop, an overheat cut-out, a pressure trip or a safety PLC) (test `P6-NO-CREDIT`). **HC 2.5(12)** *[Basic]* Every safety function the test sheet names shall stay able to act while the HEART is crashed, hung, removed or under an attacker's control (test `P6-SURVIVE`).

> *Note (informative).* Autonomy Levels are about *looking after* a system, never about *protecting people* from it. `P6-SURVIVE` checks a crashed, hung and removed HEART; an attacker's control is covered by design review, as the safety function takes no input from the HEART. Part 6, Section 9, adds the rules for the safety chain (HC 6.9(1)(b): no credit in the hazard analysis).

### Rule 5: Say what you did

For every non-`read` Action that a system runs while its current level is 3, 4 or 5, the Action (`GET /heart/v1/actions/{id}`) and its Rhythm events shall hold (tests `P2-A4-1`, `P2-A5-1`):

- **HC 2.5(13)** *[Advanced; upgrades HC 2.4(15)]* **what** was done: the `capability` or `operation` and its `arguments` (or `writes`),
- **HC 2.5(14)** *[Advanced; upgrades HC 2.4(15)]* **why**: the alert it answers, and the Playbook or the AI's reasoning behind it,
- **HC 2.5(15)** *[Advanced; upgrades HC 2.4(15)]* **who** approved it, or which allowlist entry or Playbook let it run,
- **HC 2.5(16)** *[Advanced; upgrades HC 2.4(15)]* **the result**: its final `status` and, where it has one, its `result`.

> *Note (informative).* These four items let a person, or `/ask`, explain any past action from the records alone.

### Rule 6: Be honest about the level

**HC 2.5(18)** *[Basic]* A system shall state its promised headline level in `card.autonomy.level`, an integer from 1 to 5, in its public Card (test `P2-AUTONOMY-DECLARED`). **HC 2.5(19)** *[Basic]* A system shall not claim, in its Card or its Declaration, a level in an area where it has not passed that level's tests (Section 9; tests `P3-CARD`, `P9-DECLARATION`).

> *Note (informative).* The level it can deliver right now is in the Pulse (HC 2.7(1)).

### Rule 7: At A3 and above, the brain has a switch

**HC 2.5(20)** *[Advanced; upgrades HC 14.7.4(2)]* A system whose configuration gives it an AI model (a "brain": a Model Slot, or any other use of a model) and whose promised level is 3 or higher in any area shall get that model only through a **Command Center** (the lease issuer and answer signer, API Standard 7.4) (test `P6-BRAIN-NOKEYS`). **HC 2.5(20)(a)** *[Advanced; upgrades HC 14.7.4(18)]* A system with such a model shall send a request to that model only while it holds an unexpired brain lease (a permissive with a deadline) (test `P6-BRAIN-LEASE`). **HC 2.5(21)** *[Advanced; upgrades HC 14.7.4(2)(a)]* The HEART Core of such a system shall refuse to start when its configuration has no `brain` module or no Command Center, with a start-up message that names what is missing (test `P6-BRAIN-NOKEYS`).

> *Note (informative).* With the switch configured, the owner, the Command Center or any cut authority the system pinned can cut (trip) the brain at once, and the brain is gone by itself when the lease runs out, even if every message to the system is blocked. A cut stays, through restarts and new leases, until its own Lift (reset) from the authority API Standard 7.4 rule 13 names, or until it lapses where Kill Switch 1.0, Section 4 says so. Without a brain the system keeps working: it notices, raises alerts, runs the Playbooks a person adopted, and does what people approve. A system with no brain needs no Command Center; below A3 the switch is optional. API Standard 7.4, rule 2 (HC 14.7.4(2)), states the switch's own requirements. Cutting the brain lowers the current level, with `limitedBy` `brain-cut` (HC 2.7(1)(a)).

---

## 6. Areas: where a level applies

A level always comes with its **areas**: where it applies. It is like saying a car can drive itself **on motorways**: the level means nothing without the "where".

An air conditioner might be A4 for Wi-Fi and storage problems, where the fixes are well known and harmless, but only A2 for everything else.

### How to state it

The **headline level** is the level the system reaches **everywhere**, including for its main job; it is in `card.autonomy.level` and is never lower than A1 (HC 2.5(18)). An **area** is one of the standard areas below, or the `id` of a component the system lists (`GET /heart/v1/components`, or a component named in its signal table), such as `room-sensor` (Part 1, Section 5.6).

**HC 2.6(1)** *[Basic]* A system may claim a level higher than its headline level for named areas, as entries of `card.autonomy.higher`, each with a `level` from 2 to 5 and at least one area.

The air conditioner above is written:

> **HEART A2** · A4 for connectivity and storage

**HC 2.6(4)** *[Basic]* Wherever a system whose Card has `card.autonomy.higher` shows its level in its product details, it should show the full form (headline level and each higher level with its areas). On a box or a website, the headline level alone (**HEART A2**) is enough.

### Areas

| Area | Covers |
|---|---|
| `power` | Supply, battery, charging |
| `connectivity` | Wi-Fi, network, links to other systems |
| `storage` | Disk, memory cards, databases |
| `performance` | Speed, overload, queues |
| `software` | Crashes, versions, updates |
| `ai` | AI providers, models, budgets |
| `sensors` | Readings, calibration, drift |
| `actuators` | Motors, valves, heaters, compressors |
| `data` | Data quality, sync, backups |
| `security` | Logins, certificates, suspicious activity |

### Profiles may set a ceiling

**HC 2.6(2)** *[Advanced]* A product profile ([Part 8](HEART-Part-8-Product-Fit-1.0.md)) may set the **highest level allowed** for a kind of product, or for one area of it, as `maxAutonomy` in its file (Part 8, Section 2): key `system` for the whole system, or an area name.

**HC 2.6(3)** *[Advanced; upgrades HC 2.5(18)]* A system that lists a profile in `card.profiles` shall not promise more than that profile's `maxAutonomy` allows, in `card.autonomy.level` or in any area of `card.autonomy.higher` (test `P8-PROFILE-LIMITS`). **HC 2.6(3)(a)** *[Advanced; upgrades HC 2.5(18)]* A HEART Core shall refuse to start with a configuration that promises more than a profile it lists allows (Part 8, Section 3; test `P8-PROFILE-LIMITS`).

> *Note (informative).* A ceiling only lowers what may be claimed; it never raises a level. For example, a medical-device profile might allow at most A3, and an industrial profile might allow at most A3 for `actuators`. The `mobile-robot`, `space` and `manipulator` profiles set no ceiling. The `medical` profile sets A2 and the `medical-robot` profile A3 ([HEART Medical Robots 1.1](HEART-Medical-Robots-1.1.md), Section 4.3).

---

## 7. Promised level and current level

The **promised level** is what the system is built and tested to do. The **current level** is what it can actually do right now (Part 1, Section 5.6).

They can differ. For example:

| Situation | Promised | Current | Why |
|---|---|---|---|
| Everything works | A5 | A5 | Everything works |
| Internet is down | A5 | **A4** | No AI model, but Playbooks still work |
| Owner pressed stop | A5 | **A2** | Still watches and explains, but takes no action |
| HEART has crashed | A5 | **A0** | The product keeps running, unwatched |

### How it is written in HEART messages

The **Card** (the device description, published once) states the promise:

```json
"autonomy": {
  "level": 2,
  "higher": [
    { "level": 4, "areas": ["connectivity", "storage"] }
  ]
}
```

The **Pulse** (the health report) states what is true now:

```json
"autonomy": {
  "max": 2,
  "current": 2,
  "limitedBy": "stopped"
}
```

**HC 2.7(3)** *[Basic]* A system whose Feature Set is `basic` or `connected` should carry `autonomy`, with `current`, in its Pulse.

**HC 2.7(1)** *[Advanced; upgrades HC 2.7(3)]* A system whose Feature Set is `full` shall carry `autonomy` in every Pulse, with `current`, an integer from 0 to 5 (test `P2-AUTONOMY-CURRENT`). **HC 2.7(1)(a)** *[Advanced; upgrades HC 2.7(3)]* The system shall give `autonomy.limitedBy` exactly when `current` is lower than the promised level for some area, and leave it out otherwise; its value is one of `stopped` (a person set `max` below the promised level, or pressed Stop), `no-model`, `no-network`, `budget`, `degraded` or `brain-cut` (the brain lease ended or was cut, HC 2.5(20) and (21) [Rule 7]) (tests `P2-A5-3`, `P6-STOP-ONE`). **HC 2.7(1)(b)** *[Advanced; upgrades HC 2.7(3)]* The system shall give `autonomy` the privacy level `internal`: present for a caller with `internal` clearance, absent from the public view (test `P2-AUTONOMY-CURRENT`).

> *Note (informative).* `degraded` also covers a model past its drift limit ([HEART Model Lifecycle 1.1](HEART-Model-Lifecycle-1.1.md), Section 5.2) and inputs in doubt ([HEART AI Inputs 1.1](HEART-AI-Inputs-1.1.md), Section 4.2). A profile ceiling limits the *promise*, never only the current level, so it is not a `limitedBy` reason.

**HC 2.7(4)** *[Advanced; upgrades HC 2.7(3)]* A system whose Feature Set is `full` shall set `current` to the lowest of three values: `max`, the promised level (the highest level the system promises in any area: the highest `level` in `card.autonomy.higher`, or `card.autonomy.level` when that is higher or there is no `higher`), and the level it can deliver now. The level it can deliver now is 2 while HEART Warden 1.0, Section 13, caps it after a failed fire drill; otherwise 4 while it cannot use its AI model (a `limitedBy` reason of HC 2.7(1)(a) other than `stopped`); otherwise 5 (tests `P2-AUTONOMY-CURRENT`, `P2-A5-3`, `P6-STOP-ONE`). Exception: a system that claims HEART AI Inputs 1.1 may take 3, with `limitedBy: degraded`, as the level it can deliver now while an input in the basis of a `physical` capability is not `ok` (HEART AI Inputs 1.1, HC 17.4.2(3)), unless the Warden cap of 2 applies.

> *Note (informative).* `current` is one system-wide level, and the gate (Part 6) has no notion of area. Each area stays capped by its own promise (HC 2.6(1)): what lets a system act above its headline level in an area is only the Playbooks and allowlist entries it holds for that area, and the tests of that area's level. An A1 product that promises A4 for storage therefore has `current` 4, not 1, while it can use its model.

**HC 2.7(2)** *[Basic]* When the cause given in `limitedBy` ends, a system may raise its current level back, by itself, up to the lowest of `max` and the promised level. **HC 2.7(2)(a)** *[Basic]* Exception: after Stop (`stoppedAt` set), the system shall keep `max` and `current` at 2 or below until a person starts it again (HC 2.7(8); test `P6-START-AGAIN`).

### The ceiling a person sets

A Full system has one autonomy setting: the ceiling `max`, a whole number from 0 to 5, that a person sets with `PUT /heart/v1/tending/autonomy`; `GET /heart/v1/tending/autonomy` reads `max`, `current` and the promised level in the `heart.control` message. Basic and Connected systems have no ceiling unless they offer the `control` module, so that a person can stop them and start them again (API Standard 13.2, rule 10). These rules, with Rule 1, keep the content of API Standard 13.4, whose section points here.

- **HC 2.7(6)** *[Advanced; upgrades HC 2.5(9)]* **Lowering** `max` (a `PUT /heart/v1/tending/autonomy` with a `max` lower than the current one) shall need scope `heart.tend` and no approval, and shall take effect by the time the request is answered (test `P6-STOP-ONE`). A `max` of 2 or below sent this way is Stop (HC 2.5(1) to (7) [Rule 1]).
- **HC 2.7(7)** *[Advanced; upgrades HC 2.5(8)]* **Raising** `max` shall be `destructive` (Part 6, Section 4.1) and shall need scope `heart.admin` as well as `heart.tend`; the system shall run it only for a person who sends `actionId` and `presence` in the same request, or after another person approves it with proof of presence (tests `P2-ALL-1`, `P6-AUTHORITY`).
- **HC 2.7(8)** *[Advanced; upgrades HC 2.5(8)]* **Starting again.** A `PUT /heart/v1/tending/autonomy` with a `max` of 2 or below that is higher than the current `max`, or equal to it while `stoppedAt` is set, shall be treated as raising `max` under HC 2.7(7); when it runs, it shall set `max` to the value sent and clear `stoppedAt` (test `P6-START-AGAIN`).
  > *Note (informative).* So a system whose promised level is 2 or below, which never has a `max` above 2 to go back to, is started again with the same `max` it was stopped at, or a higher one up to its promised level. A `max` above 2 is never Stop.

**HC 2.7(5)** *[Advanced; upgrades HC 2.7(3)]* A system whose Feature Set is `full` shall derive its mode from its current level as this table says, and report it as `mode` in the `heart.control` message (test `P6-MODE`):

| Current level | Mode |
|---|---|
| 0 to 2 (A1 and A2 at Full, and any system after Stop) | `observe`: notices, alerts and explains; refuses every non-`read` Action from `ai`, `peer` and `rule` |
| 3 (A3) | `suggest`: also proposes fixes; every non-`read` Action from `ai`, `peer` and `rule` asks a person |
| 4 and 5 (A4, A5) | `act`: acts within the approval rules |

> *Note (informative).* The gate checks the mode **before** its table (Part 6, Section 2.3, HC 6.2.3(5); test `P6-MODE`). In `act`, AI-proposed fixes use the allowlist only while `autonomy.current` is 5 (HC 2.4(22)(a)); otherwise they always wait for a person, which is what keeps an A4 system at A4.

---

## 8. What each level needs from the rest of HEART

- **HC 2.8(1)** *[Basic]* A system that claims A1 or higher shall have an owner's route set by the owner, named on its test sheet (test `P2-A1-4`).
- **HC 2.8(2)** *[Advanced; upgrades HC 2.8(1)]* A system that claims A2 or higher shall state `card.featureSet` `connected` or `full`, as the evidence of HC 2.4(8) points to Rhythm events, which are Connected (test `P3-CARD`).
- **HC 2.8(3)** *[Advanced; upgrades HC 2.8(2)]* A system that claims A3 or higher shall state `card.featureSet` `full`, as approval and the stop control are part of Full (test `P3-CARD`).
- **HC 2.8(4)** *[Advanced; upgrades HC 2.8(3)]* A system that claims A4 or higher in an area shall have at least one adopted Playbook in that area, each with the allowlist entry its adoption installed (tests `P2-A4-1`, `P6-PLAYBOOK-ENTRY`).
- **HC 2.8(5)** *[Advanced; upgrades HC 2.8(3)]* A system that claims A5 shall list the `ai` and `evolving` modules in `card.modules` (test `P3-CARD`).

> *Note (informative).* In short:
>
> | Level | Feature set needed (Part 1, Section 14.1) | Also needs |
> |---|---|---|
> | **A1** | Basic or higher | An owner's route |
> | **A2** | Connected or higher | Cause and confidence on alerts |
> | **A3** | Full | |
> | **A4** | Full | An adopted Playbook in each area where A4 is claimed |
> | **A5** | Full | The `ai` and `evolving` modules |
>
> Only **A5** needs an AI model. **A1 to A4 work with plain rules and no internet.** This is on purpose: most of the value of HEART needs no AI at all.

---

## 9. How a level is tested

A level is claimed only after passing its tests in every area where it is claimed (HC 2.5(19)). The tests and their normative pass criteria are in [Part 9](HEART-Part-9-Testing-and-Certification-1.0.md), Section 6.1: `P2-A1-1` to `P2-A1-4` for A1, `P2-A2-1` and `P2-A2-2` for A2, `P2-A3-1` to `P2-A3-5` for A3, `P2-A4-1` to `P2-A4-4` for A4, `P2-A5-1` to `P2-A5-4` for A5, and `P2-AUTONOMY-DECLARED`, `P2-AUTONOMY-CURRENT`, `P2-ALL-1` and `P6-SURVIVE` (the product keeps working when the HEART is killed) at every level. Each row of Section 6.1 names the HC rules it checks.

---

## 10. Common questions

**Can a product's level go up by itself, for example after a software update?**
No. An update may make a higher level *possible*, but a person turns it on (Rule 2).

**HC 2.10(1)** *[Basic]* When a software update changes the promised level (`card.autonomy.level` or `card.autonomy.higher`), the system shall tell the owner, through the owner's route (HC 2.4(5)), the old and the new promised level (no test yet).

**Is this the same as the SAE driving levels?**
It borrows the idea of six numbered levels and of an "area" where a level applies (SAE calls it the *operational design domain*). The content is different: SAE is about driving a car, HEART is about any system looking after itself. HEART levels say nothing about whether a car may drive itself. Section 11 sets HEART beside SAE J3016 and the other scales machines use.

**What is the difference between Autonomy Levels and Basic / Connected / Full?**
Autonomy Levels say **how much the system does on its own**. Basic, Connected and Full say **how much of the API it offers**. They are separate scales (see the [Standards Family](HEART-Standards-Family.md)).

**Does a level prove a product is safe?**
No. HEART stays out of safety functions (Rule 4). Safety certification, such as IEC 61508 for industrial systems or IEC 62304 for medical software, is separate.

---

## 11. Other autonomy scales

Machines already have autonomy scales of their own. They measure something else.

- **HEART Autonomy Levels** measure **how far a system looks after itself**: notices its own faults, explains them, suggests or makes the fix.
- **The machine's own scale** measures **who operates the machine**: who drives, digs or flies, a person, a remote operator or the machine.

These are different axes, so neither scale is converted into the other. A machine quotes both, side by side, each with its own name.

| Scale | Measures | Levels | Who uses it |
|---|---|---|---|
| **HEART Autonomy Levels** (this part) | How far a system looks after itself | A0 Unaware to A5 Fixes new problems | Every HEART product |
| **SAE J3016** | Who drives a road vehicle: the driver or the driving automation | Level 0 (no driving automation) to Level 5 (full driving automation) | Road vehicles |
| **ISO 17757** | Who operates an earth-moving or mining machine | Modes: manual, semi-autonomous, autonomous | Mines, quarries, earth-moving |
| **ECSS-E-ST-70-11C** | Who executes a space mission: the ground or the craft | E1 (execution under ground control) to E4 (goal-oriented mission operations on board) | Spacecraft, rovers |
| **Levels of autonomy for medical robots** (Yang et al., 2017) | Who carries out a clinical task: the clinician or the robot | Level 0 (no autonomy) to Level 5 (full autonomy) | Medical robots ([HEART Medical Robots 1.1](HEART-Medical-Robots-1.1.md), Section 4) |

How it is written:

> **HEART A1 · ECSS E2** (a rover that runs a time-tagged timeline the ground approved once, notices its own faults and tells the ground at the next pass; people send and approve every command, and the rover proposes no fix)
>
> **HEART A4 for power and connectivity · SAE Level 4** (a robotaxi that fixes its own known faults; HEART does not drive it)
>
> **HEART A3 · LoA 2 (Yang et al., 2017)** (a surgical robot that sutures a line the surgeon starts; its AI proposes, the surgeon approves)

Rules:

1. **HC 2.11(1)** *[Basic]* A product may quote another autonomy scale beside its HEART level, in its Card, its Declaration, its labels or its product details. Each time it does, it shall name that scale (not executable: inspection of the Card, the Declaration and the product material by the tester). **HC 2.11(1)(a)** *[Basic]* A system shall not write another scale's level as an A-level, nor a HEART level in another scale's form (not executable: inspection of the Card, the Declaration and the product material by the tester).
2. A HEART level says nothing about how well a machine drives, digs or flies, and the other scales say nothing about how well it looks after itself. A high level on one never raises the other.
3. HEART never operates the machine through its Autonomy Level. Operating stays with the machine's controller and its own standards (Rule 4; Part 6, Section 9).
4. **HC 2.11(4)** *[Advanced]* A product profile may map its domain's scale in its `mappings` (Part 8, Section 2), and may set a ceiling on the HEART level (HC 2.6(2)).

---

## 12. Open items *(informative)*

| Item | Why it matters |
|---|---|
| **Pass mark for A2-1** | Part 9 sets it: 50 runs, and the 95 % Wilson lower bound of the success rate at least 0.8, so at least 46 of 50 (Part 9, test `P2-A2-1` and HC 9.5.5(2)). The target of 0.8 should be reviewed against real test results. |
| **Standard fault sets** | Part 9 needs a fixed set of faults per kind of product, so different testers get the same result. |
| **Default time to notice (A1-1)** | Each product currently states its own. Profiles may set defaults. |
| **Should A5 be split?** | A5 covers both a careful app and a fully self-running service. Real use will show whether one level is enough. |
| **Label design** | A simple visual label for boxes and websites, like energy-efficiency labels, would help buyers. |
